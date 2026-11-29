"""The main matching step. match() checks every role, scores it, gives it a tier and ranks.

Only roles with nothing left to confirm go on the shortlist. Roles that could
suit but need something checked go in to_check, so a coordinator doesn't
refer someone to a role that falls through later.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Optional

from .checks import run_all_checks
from .concepts import ConceptMap
from .fit import Fit, score_fit
from .interests import read_interests
from .models import FAIL, UNKNOWN, Check, InputError, Opportunity, Volunteer
from .restricted import Verification, verified_for
from .validation import problems_with_opportunities, problems_with_verifications, problems_with_volunteer

MAX_RECOMMENDATIONS = 3


class Tier:
    STRONG = "strong fit"
    WEAKER = "weaker but viable"
    UNCONFIRMED = "unconfirmed"
    NO_MATCH = "possible but not a match"
    EXCLUDED = "excluded"

    ORDER = [STRONG, WEAKER, UNCONFIRMED, NO_MATCH, EXCLUDED]


# Shown with every result, so the assumptions are visible
RULES = [
    "A missing fact is treated as unknown. It never counts as a pass or a fail.",
    "Only roles with nothing left to confirm are recommended. Roles that could suit "
    "but need something checked are listed separately.",
    "A role listed as online needs no travel, so distance is not checked for it.",
    "Distances are used exactly as the records give them, measured from the volunteer's location. "
    "A role shown with a distance is treated as in person, as the candidate pack states.",
    "Where a record lists no requirement, the record is taken as it stands. "
    "That does not prove no check applies.",
    "A safeguarding clearance only counts once a coordinator has verified it for that role. "
    "It is never taken as verified from what the volunteer says.",
    "Activity tags such as 'one-to-one support' come from data/concepts.json. They are our reading "
    "of the listing text, not part of the record, so they only affect ranking. Whether a role is "
    "possible is decided by recorded facts alone.",
]


@dataclass
class Settings:
    max_results: int = MAX_RECOMMENDATIONS
    strong_fit_from: float = 0.75

    def problems(self) -> list[str]:
        if not isinstance(self.max_results, int) or not 1 <= self.max_results <= MAX_RECOMMENDATIONS:
            return [f"The number of recommendations must be between 1 and {MAX_RECOMMENDATIONS}."]
        return []


@dataclass
class Candidate:
    opportunity: Opportunity
    concepts: dict[str, str]
    checks: list[Check]
    fit: Fit
    fit_level: str = ""  # "strong", "partial" or "none"
    tier: str = ""

    @property
    def failed_checks(self) -> list[Check]:
        return [check for check in self.checks if check.status == FAIL]

    @property
    def open_questions(self) -> list[Check]:
        return [check for check in self.checks if check.status == UNKNOWN]

    @property
    def travel_miles(self) -> float:
        # only used to break ties
        if self.opportunity.mode == "online":
            return 0.0
        if self.opportunity.distance_miles is None:
            return float("inf")
        return float(self.opportunity.distance_miles)


@dataclass
class MatchResult:
    volunteer: Volunteer
    settings: Settings
    shortlist: list[Candidate]
    to_check: list[Candidate]
    others: list[Candidate]
    summary: list[str]
    rules: list[str]
    input_notes: list[str]
    interest_notes: list[str]
    verified: frozenset = frozenset()

    @property
    def assumptions(self) -> list[str]:
        return self.rules + self.input_notes + self.interest_notes

    def find(self, opportunity_id: str) -> Candidate:
        for candidate in self.shortlist + self.to_check + self.others:
            if candidate.opportunity.id == opportunity_id:
                return candidate
        raise KeyError(opportunity_id)


def match(volunteer: Volunteer, opportunities: list[Opportunity], concept_map: ConceptMap,
          settings: Optional[Settings] = None, verifications: list[Verification] = ()) -> MatchResult:
    settings = settings or Settings()

    problems = settings.problems()
    problems += problems_with_opportunities(opportunities)
    problems += problems_with_volunteer(volunteer)
    problems += problems_with_verifications(verifications, opportunities)
    if problems:
        raise InputError(problems)

    # coordinator records are joined here by id, the volunteer object isn't changed
    verified = frozenset(verified_for(volunteer.id, verifications))

    interests, interest_notes = read_interests(volunteer.preferences, concept_map)
    if not volunteer.preferences:
        interest_notes.append("No interests were given, so roles are checked but not ranked for fit.")
    elif not interests:
        interest_notes.append("None of the interests could be read, so roles are checked but not ranked for fit.")

    candidates = [judge(o, volunteer, interests, concept_map, settings, verified) for o in opportunities]

    # best fit first, then shorter journey, then title so the order is always the same
    candidates.sort(key=lambda c: (-c.fit.score, c.travel_miles, c.opportunity.title))

    confirmed = [c for c in candidates if c.tier in (Tier.STRONG, Tier.WEAKER)]
    unconfirmed = [c for c in candidates if c.tier == Tier.UNCONFIRMED]

    shortlist = confirmed[: settings.max_results]
    to_check = unconfirmed[: settings.max_results]

    listed_ids = {c.opportunity.id for c in shortlist + to_check}
    others = [c for c in candidates if c.opportunity.id not in listed_ids]
    others.sort(key=lambda c: Tier.ORDER.index(c.tier))

    return MatchResult(
        volunteer=volunteer,
        settings=settings,
        shortlist=shortlist,
        to_check=to_check,
        others=others,
        summary=summarise(shortlist, to_check, candidates, settings),
        rules=list(RULES),
        input_notes=list(volunteer.notes) + _verification_notes(volunteer, verified, opportunities),
        interest_notes=interest_notes,
        verified=verified,
    )


def _verification_notes(volunteer, verified, opportunities) -> list[str]:
    titles = {o.id: o.title for o in opportunities}
    notes = []
    for credential, role_id in sorted(verified):
        label = credential.replace("_", " ")
        note = f"Coordinator records show the volunteer's {label} has been verified for {titles[role_id]}."
        said = volunteer.credentials.get(credential)
        if said != "yes":
            note += f" Their own details say '{said or 'not mentioned'}', so the coordinator's record is used."
        notes.append(note)
    return notes


def judge(opportunity, volunteer, interests, concept_map, settings, verified=frozenset()) -> Candidate:
    concepts = concept_map.find_concepts(opportunity.full_text)

    candidate = Candidate(
        opportunity=opportunity,
        concepts=concepts,
        checks=run_all_checks(opportunity, volunteer, verified),
        fit=score_fit(concepts, interests, concept_map),
    )
    candidate.fit_level = _fit_level(candidate.fit, settings)
    candidate.tier = _pick_tier(candidate)
    return candidate


def _fit_level(fit: Fit, settings: Settings) -> str:
    if not fit.judged:
        return "partial"
    if fit.score >= settings.strong_fit_from:
        return "strong"
    if fit.score > 0:
        return "partial"
    return "none"


def _pick_tier(candidate: Candidate) -> str:
    if candidate.failed_checks:
        return Tier.EXCLUDED
    if candidate.fit_level == "none":
        return Tier.NO_MATCH
    if candidate.open_questions:
        return Tier.UNCONFIRMED
    if candidate.fit_level == "strong":
        return Tier.STRONG
    return Tier.WEAKER


def summarise(shortlist, to_check, candidates, settings) -> list[str]:
    tiers = Counter(c.tier for c in candidates)
    lines = [
        f"Checked {len(candidates)} roles: {len(shortlist)} recommended, {len(to_check)} to check first, "
        f"{tiers[Tier.NO_MATCH]} possible but not a match, {tiers[Tier.EXCLUDED]} excluded."
    ]

    if not shortlist:
        lines.append("No role can be recommended on confirmed information.")
    elif len(shortlist) < settings.max_results:
        lines.append(
            f"Only {len(shortlist)} role{'s' if len(shortlist) > 1 else ''} can be recommended on "
            f"confirmed information, so fewer than {settings.max_results} are shown."
        )

    strong_but_unconfirmed = [c for c in to_check if c.fit_level == "strong"]
    if strong_but_unconfirmed and not any(c.tier == Tier.STRONG for c in shortlist):
        names = ", ".join(c.opportunity.title for c in strong_but_unconfirmed)
        lines.append(f"The closest match needs something confirmed first: {names}.")

    if not shortlist and not to_check:
        lines.extend(_empty_reasons(candidates, tiers))

    return lines


def _empty_reasons(candidates, tiers) -> list[str]:
    lines = []

    first_reasons = Counter(c.failed_checks[0].name for c in candidates if c.tier == Tier.EXCLUDED)
    if first_reasons:
        detail = ", ".join(f"{name} {count}" for name, count in first_reasons.most_common())
        lines.append(f"Roles ruled out by a hard check, by first reason: {detail}.")

    if tiers[Tier.NO_MATCH]:
        lines.append("Some roles are possible but match nothing the volunteer asked for.")

    return lines
