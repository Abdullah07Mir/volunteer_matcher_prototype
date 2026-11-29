"""Matching volunteers to opportunities, for the TeamKinetic x NTU KTP exercise.

This package only makes decisions. It does not print anything or serve web
pages; that is done in the interface package. Typical use:

    from matcher import ConceptMap, load_opportunities, load_volunteer, match

    result = match(
        load_volunteer("cases/case_a.json"),
        load_opportunities("data/opportunities.json"),
        ConceptMap.from_file("data/concepts.json"),
    )
    for candidate in result.shortlist:
        print(candidate.opportunity.title, candidate.tier)
"""

from .concepts import ConceptMap
from .models import (
    InputError,
    Opportunity,
    Preference,
    Volunteer,
    load_opportunities,
    load_volunteer,
    volunteer_from_dict,
)
from .restricted import Verification, load_verifications
from .shortlist import MAX_RECOMMENDATIONS, Candidate, MatchResult, Settings, Tier, match

__all__ = [
    "MAX_RECOMMENDATIONS",
    "Candidate",
    "ConceptMap",
    "InputError",
    "MatchResult",
    "Opportunity",
    "Preference",
    "Settings",
    "Tier",
    "Verification",
    "Volunteer",
    "load_opportunities",
    "load_verifications",
    "load_volunteer",
    "match",
    "volunteer_from_dict",
]
