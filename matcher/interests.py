"""Turns the volunteer's preferences into concepts, including things they want to avoid."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .concepts import ConceptMap, normalise
from .models import Preference

NEGATIVE_WORDS = ["not", "no", "never", "avoid", "without", "dont", "don t", "cannot", "can t", "won t", "wouldn t"]


@dataclass
class Interest:
    concepts: list[str]
    weight: float
    said: str
    to_avoid: bool = False


def read_interests(preferences: list[Preference], concept_map: ConceptMap):
    """Returns (interests, notes). Every preference gets a note, even if it couldn't be read."""
    interests = []
    notes = []

    for preference in preferences:
        liked, disliked = _concepts_in(preference, concept_map)

        if not liked and not disliked:
            notes.append(
                f"Could not link '{preference.text}' to a known activity, so it was not "
                f"used for ranking. Adding a phrase to data/concepts.json would fix this."
            )
            continue

        if liked:
            interests.append(Interest(liked, preference.weight, preference.text))
        if disliked:
            interests.append(Interest(disliked, preference.weight, preference.text, to_avoid=True))

        notes.append(_reading_note(preference, liked, disliked, concept_map))

    return interests, notes


def split_on_negative(text: str) -> tuple[str, str]:
    """'one to one, not in a group' -> ('one to one', 'not in a group')"""
    padded = f" {normalise(text)} "

    positions = []
    for word in NEGATIVE_WORDS:
        for found in re.finditer(f" {re.escape(word)} ", padded):
            # skip "people who can't ..." - that's about the people being helped
            if not _after_who_or_that(padded[: found.start()]):
                positions.append(found.start())

    if not positions:
        return text, ""

    cut = min(positions)
    return padded[:cut], padded[cut:]


def _after_who_or_that(text_before: str) -> bool:
    return re.search(r"\b(?:who|that|which)(?: are| is| do| does)?$", text_before) is not None


def _concepts_in(preference: Preference, concept_map: ConceptMap):
    wanted, unwanted = split_on_negative(preference.text)
    liked = list(concept_map.find_concepts(wanted))
    disliked = [c for c in concept_map.find_concepts(unwanted) if c not in liked]
    return liked, disliked


def _reading_note(preference, liked, disliked, concept_map) -> str:
    parts = []
    if liked:
        parts.append(" + ".join(concept_map.label(c) for c in liked))
    if disliked:
        parts.append("avoiding " + " + ".join(concept_map.label(c) for c in disliked))

    return f"'{preference.text}' read as {', '.join(parts)} (weight {preference.weight:g})."
