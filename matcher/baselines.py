"""Two simple searches (keyword match and a time/distance filter) to compare the matcher with."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .checks import miles
from .explain import join_with_and, short_reason
from .models import DAY_NAMES, Opportunity, Volunteer
from .matching import MatchResult, Tier

COMMON_WORDS = {
    "a", "an", "and", "the", "to", "of", "in", "on", "at", "for", "with", "by",
    "i", "me", "my", "is", "are", "be", "can", "would", "like", "ideally",
    "already", "have", "some", "or",
}


@dataclass
class BaselinePick:
    opportunity: Opportunity
    reason: str


@dataclass
class Comparison:
    name: str
    how: str  # one line on how this method picks roles
    picks: list[BaselinePick]
    notes: list[str] = field(default_factory=list)


MATCHER_HOW = ("Checks days, travel and requirements first, then ranks what is left by interests, "
               "using the concept map. Roles with something unconfirmed go in a separate list.")


def keyword_search(opportunities: list[Opportunity], volunteer: Volunteer, limit: int = 3) -> list[BaselinePick]:
    search_words = _words(" ".join(p.text for p in volunteer.preferences))

    found = []
    for opportunity in opportunities:
        shared = sorted(search_words & _words(opportunity.full_text))
        if shared:
            found.append((opportunity, shared))

    # sort is stable, so ties stay in record order
    found.sort(key=lambda pair: len(pair[1]), reverse=True)

    return [
        BaselinePick(opportunity, "matching words: " + ", ".join(shared))
        for opportunity, shared in found[:limit]
    ]


def time_and_distance_filter(opportunities: list[Opportunity], volunteer: Volunteer,
                             limit: int = 3) -> list[BaselinePick]:
    kept = []
    for opportunity in opportunities:
        free_then = opportunity.day in volunteer.days and opportunity.time in volunteer.times
        distance = _distance_if_reachable(opportunity, volunteer)
        if free_then and distance is not None:
            kept.append((opportunity, distance))

    # nearest first
    kept.sort(key=lambda pair: pair[1])

    picks = []
    for opportunity, distance in kept[:limit]:
        when = f"{DAY_NAMES.get(opportunity.day, opportunity.day)} {opportunity.time}"
        where = "online" if opportunity.mode == "online" else miles(distance)
        picks.append(BaselinePick(opportunity, f"{when}, {where}"))
    return picks


def compare_with_simple_search(result: MatchResult, opportunities: list[Opportunity]) -> list[Comparison]:
    limit = result.settings.max_results
    comparisons = [
        Comparison(
            "Keyword search",
            "Ranks roles by how many of the volunteer's words appear in the listing. "
            "It doesn't know what the words mean and never looks at requirements.",
            keyword_search(opportunities, result.volunteer, limit),
        ),
        Comparison(
            "Time and distance filter",
            "Keeps any role at a time the volunteer is free and within their travel distance, "
            "nearest first. Interests and requirements are ignored, and a role with no distance is dropped.",
            time_and_distance_filter(opportunities, result.volunteer, limit),
        ),
    ]
    for comparison in comparisons:
        comparison.notes = _differences(comparison, result)
    return comparisons


def _distance_if_reachable(opportunity: Opportunity, volunteer: Volunteer):
    # like a basic "distance <= limit" filter, so a missing distance is just dropped
    if opportunity.mode == "online":
        return 0.0 if volunteer.online_ok else None

    if not volunteer.in_person_ok:
        return None
    if opportunity.distance_miles is None or volunteer.max_travel_miles is None:
        return None
    if opportunity.distance_miles > volunteer.max_travel_miles:
        return None
    return opportunity.distance_miles


def _differences(comparison: Comparison, result: MatchResult) -> list[str]:
    notes = []
    picked_ids = set()
    volunteer = result.volunteer

    for pick in comparison.picks:
        candidate = result.find(pick.opportunity.id)
        picked_ids.add(candidate.opportunity.id)
        title = candidate.opportunity.title

        if candidate.tier == Tier.EXCLUDED:
            why = short_reason(candidate.failed_checks[0], candidate.opportunity, volunteer)
            notes.append(f"Suggests {title}, but {why}.")
        elif candidate.tier == Tier.NO_MATCH:
            notes.append(f"Suggests {title}, which has nothing the volunteer asked for.")
        elif candidate.open_questions:
            why = short_reason(candidate.open_questions[0], candidate.opportunity, volunteer)
            notes.append(f"Suggests {title} without any warning, but {why}.")

    for candidate in result.shortlist:
        if candidate.opportunity.id not in picked_ids:
            notes.append(f"Misses {candidate.opportunity.title}, which this matcher recommends.")

    for candidate in result.to_check:
        if candidate.opportunity.id not in picked_ids:
            notes.append(f"Leaves out {candidate.opportunity.title}, which this matcher puts under Check first.")

    if not notes:
        notes.append("Same roles as this matcher, but with no reasons and no checks.")
    return notes


def also_check_first(result: MatchResult) -> str:
    if not result.to_check:
        return ""
    names = join_with_and([c.opportunity.title for c in result.to_check])
    return f"This matcher also puts {names} under Check first."


def _words(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in COMMON_WORDS}
