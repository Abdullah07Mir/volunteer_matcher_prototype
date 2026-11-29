"""Shared set-up for the tests: the real data files and a few small helpers."""

import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))

from matcher import ConceptMap, load_opportunities, load_volunteer  # noqa: E402

OPPORTUNITIES = load_opportunities(PROJECT / "data" / "opportunities.json")
CONCEPTS = ConceptMap.from_file(PROJECT / "data" / "concepts.json")
CLEARANCE = "safeguarding_clearance"


def case(letter: str):
    """A fresh copy of Case A or Case B, safe to change inside a test."""
    return load_volunteer(PROJECT / "cases" / f"case_{letter.lower()}.json")


def opportunity(opportunity_id: str):
    return next(o for o in OPPORTUNITIES if o.id == opportunity_id)


def titles(candidates) -> list:
    return [c.opportunity.title for c in candidates]
