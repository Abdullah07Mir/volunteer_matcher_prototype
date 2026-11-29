"""Plain-language explanations for each result.

Every shortlisted role gets two short notes. One is for the volunteer: why it
was suggested and what is still unknown. The other is for the coordinator:
what to check before referring. These functions only build sentences, so the
terminal and the web page say the same thing.
"""

from __future__ import annotations

from .models import PASS
from .shortlist import Candidate, Tier


def tier_label(candidate: Candidate) -> str:
    if candidate.tier != Tier.UNCONFIRMED:
        return candidate.tier
    if candidate.fit_level == "strong":
        return "unconfirmed: strong fit if confirmed"
    return "unconfirmed: partial fit if confirmed"


def reasons_for_volunteer(candidate: Candidate) -> str:
    # The "no requirement listed" check is left out. It is not a reason to pick
    # a role, and the coordinator note already mentions it.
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
    """Ways the role falls short of what the volunteer asked for."""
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
    """A one-line reason for a role that did not make the shortlist."""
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


def join_with_and(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]
