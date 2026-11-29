"""Explaining what changed between two results, such as Case A and Case B.

The brief asks to see how the system responds when the volunteer's
circumstances change. Rather than leaving the reader to compare two printouts,
this lists what changed in the input and, for every role that moved, where it
moved and why.
"""

from __future__ import annotations

from .shortlist import Candidate, MatchResult, Tier


def input_changes(before: MatchResult, after: MatchResult) -> list[str]:
    old, new = before.volunteer, after.volunteer
    changes = []

    def compare(label, old_value, new_value):
        if old_value != new_value:
            changes.append(f"{label}: {_show(old_value)} -> {_show(new_value)}")

    compare("Days free", old.days, new.days)
    compare("Times free", old.times, new.times)
    compare("Can volunteer online", old.online_ok, new.online_ok)
    compare("Can volunteer in person", old.in_person_ok, new.in_person_ok)
    compare("Furthest travel (miles)", old.max_travel_miles, new.max_travel_miles)
    compare("Credentials", _credentials(old), _credentials(new))
    compare("Interests", _interests(old), _interests(new))
    return changes


def role_changes(before: MatchResult, after: MatchResult) -> tuple[list[str], list[str]]:
    """Returns (lines for roles that moved, titles of roles that stayed where they were)."""
    moved, unchanged = [], []

    for old in _in_order(before):
        new = after.find(old.opportunity.id)
        old_place, new_place = place(before, old), place(after, new)

        if old_place == new_place:
            unchanged.append(f"{old.opportunity.title} ({new_place})")
        else:
            moved.append(f"{old.opportunity.title}: {old_place} -> {new_place}. {_reason(old, new)}")

    return moved, unchanged


def place(result: MatchResult, candidate: Candidate) -> str:
    """Where a role ended up, in words: "recommended #1", "check first" and so on."""
    for number, shortlisted in enumerate(result.shortlist, start=1):
        if shortlisted.opportunity.id == candidate.opportunity.id:
            return f"recommended #{number}"
    if any(c.opportunity.id == candidate.opportunity.id for c in result.to_check):
        return "check first"
    if candidate.tier in (Tier.STRONG, Tier.WEAKER):
        return "suitable, but below the top recommendations"
    return candidate.tier


def _reason(old: Candidate, new: Candidate) -> str:
    """The first check whose result changed, or failing that, a change in fit."""
    old_checks = {check.name: check for check in old.checks}
    for check in new.checks:
        previous = old_checks.get(check.name)
        if previous is None or previous.status != check.status:
            return f"Why: {check.detail}"

    if old.fit.score != new.fit.score:
        return f"Why: its fit changed from {old.fit.score:g} to {new.fit.score:g}."

    return "Its own checks and fit did not change. It moved because other roles moved."


def _in_order(result: MatchResult) -> list[Candidate]:
    return result.shortlist + result.to_check + result.others


def _credentials(volunteer) -> dict:
    return {name: (c.held, sorted(c.verified_for)) for name, c in volunteer.credentials.items()}


def _interests(volunteer) -> list:
    return [(p.text, p.weight) for p in volunteer.preferences]


def _show(value) -> str:
    if value is True:
        return "yes"
    if value is False:
        return "no"
    if value is None:
        return "not given"
    if isinstance(value, list):
        return ", ".join(str(item) for item in value) or "none"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)
