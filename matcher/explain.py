"""Builds the explanation text for each role: one note for the volunteer, one for the coordinator."""

from __future__ import annotations

from .checks import miles
from .models import FAIL, PASS, Check, Opportunity, Volunteer
from .matching import Candidate, Tier


def tier_label(candidate: Candidate) -> str:
    if candidate.tier != Tier.UNCONFIRMED:
        return candidate.tier
    if candidate.fit_level == "strong":
        return "unconfirmed (would be a strong fit)"
    return "unconfirmed (would be a partial fit)"


def reasons_for_volunteer(candidate: Candidate) -> str:
    # skip "no requirement listed", it isn't a reason to pick the role
    reasons = [
        check.detail
        for check in candidate.checks
        if check.status == PASS and check.name != "requirements"
    ]

    if candidate.fit.matched:
        matches = [f"{wanted} (listing says '{phrase}')" for wanted, phrase in candidate.fit.matched]
        reasons.append("Matches " + join_with_and(matches) + ".")

    return " ".join(reasons)


def gaps(candidate: Candidate) -> list[str]:
    fit = candidate.fit
    lines = []

    for avoided, phrase in fit.avoided:
        lines.append(f"The listing points to {avoided} ('{phrase}'), which you would rather avoid.")

    for wanted, instead, phrase in fit.conflicts:
        lines.append(f"The listing points to {instead} ('{phrase}'), and you asked for {wanted}.")

    already_explained = {wanted for wanted, _, _ in fit.conflicts}
    for wanted in fit.missing:
        if wanted not in already_explained:
            lines.append(f"Nothing in the listing points to {wanted}.")

    return lines


def note_for_coordinator(candidate: Candidate) -> str:
    still_to_confirm = [check.to_confirm for check in candidate.open_questions]
    if still_to_confirm:
        return " ".join(still_to_confirm)

    no_requirement_listed = any(check.name == "requirements" for check in candidate.checks)
    if no_requirement_listed:
        return "Nothing outstanding. The record lists no extra requirement."
    return "Nothing outstanding."


def why_left_out(candidate: Candidate) -> str:
    if candidate.tier == Tier.EXCLUDED:
        return " ".join(check.detail for check in candidate.failed_checks)

    if candidate.tier == Tier.NO_MATCH:
        return _no_match_reason(candidate)

    if candidate.tier == Tier.UNCONFIRMED:
        return "Also needs checking. " + " ".join(check.detail for check in candidate.open_questions)

    return "Also suitable, but ranked below the recommendations."


def _no_match_reason(candidate: Candidate) -> str:
    if candidate.fit.avoided:
        text = "Possible, but what it matches is outweighed by something you would rather avoid."
    else:
        text = "Possible, but nothing in the listing matches what you asked for."

    points_elsewhere = [line for line in gaps(candidate) if line.startswith("The listing points to")]
    if points_elsewhere:
        text += " " + points_elsewhere[0]

    if candidate.open_questions:
        text += " " + " ".join(check.detail for check in candidate.open_questions)

    return text


def short_reason(check: Check, opportunity: Opportunity, volunteer: Volunteer) -> str:
    # The check details talk to the volunteer ("your 3 mile limit"). This is the
    # same thing in a few words about the volunteer, for the comparison and for
    # "what changed".
    if check.name == "availability":
        if check.status == PASS:
            return "the volunteer is free at that time"
        if check.status == FAIL:
            return "it runs when the volunteer is not free"
        return "the record doesn't say when it runs"

    if check.name == "location":
        if check.status == PASS:
            if opportunity.mode == "online":
                return "it's online, so there's no travel"
            return f"it's {miles(opportunity.distance_miles)} away, within the volunteer's limit"
        if check.status == FAIL:
            if opportunity.mode == "online":
                return "it's online only and the volunteer can't do online"
            if not volunteer.in_person_ok:
                return "it's in person and the volunteer can only do online"
            return f"it's {miles(opportunity.distance_miles)} away, further than the volunteer can travel"
        if opportunity.mode is None:
            return "the record doesn't say if it's online or in person"
        if volunteer.max_travel_miles is None:
            return "the volunteer hasn't said how far they can travel"
        return "the record doesn't give a distance"

    label = check.name.replace("requirement: ", "")
    if check.name == "requirements":
        return "the record lists no extra requirement"
    if check.status == PASS:
        return f"the volunteer's {label} has been verified for this role"
    if check.status == FAIL:
        return f"it needs a {label} and the volunteer doesn't have one"
    return f"the volunteer's {label} hasn't been confirmed for this role"


def join_with_and(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]
