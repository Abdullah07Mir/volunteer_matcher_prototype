"""Two simple searches to compare the matcher against.

keyword_search ranks roles by how many of the volunteer's words appear in the
listing. time_and_distance_filter keeps roles that fit the volunteer's time
and travel, the way a basic search filter would. Neither one reads meaning or
looks at requirements, and that difference is what the comparison shows.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .checks import miles
from .models import Opportunity, Volunteer
from .shortlist import MatchResult, Tier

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
    picks: list[BaselinePick]
    notes: list[str] = field(default_factory=list)


def keyword_search(opportunities: list[Opportunity], volunteer: Volunteer, limit: int = 3) -> list[BaselinePick]:
    search_words = _words(" ".join(p.text for p in volunteer.preferences))

    found = []
    for opportunity in opportunities:
        shared = sorted(search_words & _words(opportunity.full_text))
        if shared:
            found.append((opportunity, shared))

    # Most shared words first. sort() keeps ties in the order of the records.
    found.sort(key=lambda pair: len(pair[1]), reverse=True)

    return [
        BaselinePick(opportunity, "shares the words " + ", ".join(shared))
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

    # Nearest first. sort() keeps ties in the order of the records.
    kept.sort(key=lambda pair: pair[1])

    picks = []
    for opportunity, distance in kept[:limit]:
        where = "online" if opportunity.mode == "online" else miles(distance)
        picks.append(BaselinePick(opportunity, f"available and in range ({where})"))
    return picks


def compare_with_simple_search(result: MatchResult, opportunities: list[Opportunity]) -> list[Comparison]:
    limit = result.settings.max_results
    comparisons = [
        Comparison("Keyword search", keyword_search(opportunities, result.volunteer, limit)),
        Comparison("Time and distance filter", time_and_distance_filter(opportunities, result.volunteer, limit)),
    ]
    for comparison in comparisons:
        comparison.notes = _differences(comparison, result)
    return comparisons


def _distance_if_reachable(opportunity: Opportunity, volunteer: Volunteer):
    """Distance in miles if a plain filter would keep the role, otherwise None.

    Like a basic "distance <= limit" filter, a role with no recorded distance
    is quietly dropped.
    """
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
    """What the simple search got wrong or missed, judged by the matcher's checks."""
    notes = []
    picked_ids = set()

    for pick in comparison.picks:
        candidate = result.find(pick.opportunity.id)
        picked_ids.add(candidate.opportunity.id)
        title = candidate.opportunity.title

        if candidate.tier == Tier.EXCLUDED:
            notes.append(f"Suggests {title}, which fails a hard check: {candidate.failed_checks[0].detail}")
        elif candidate.tier == Tier.NO_MATCH:
            notes.append(f"Suggests {title}, which matches nothing the volunteer asked for.")
        elif candidate.open_questions:
            notes.append(f"Suggests {title} with no warning. Still open: {candidate.open_questions[0].detail}")

    for candidate in result.shortlist:
        if candidate.opportunity.id not in picked_ids:
            notes.append(f"Does not find {candidate.opportunity.title}, which this matcher recommends.")

    for candidate in result.to_check:
        if candidate.opportunity.id not in picked_ids:
            notes.append(f"Never mentions {candidate.opportunity.title}, which this matcher flags to check first.")

    if not notes:
        notes.append("Same picks as this matcher, though without reasons or checks.")
    return notes


def _words(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in COMMON_WORDS}
