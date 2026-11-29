"""Reading what the volunteer would like to do.

Each preference is run through the concept map. Words after "not", "no",
"avoid" and similar are read as things the volunteer would rather not do.
Every reading is written down as a note, so a misreading can be seen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .concepts import ConceptMap, normalise
from .models import Preference

NEGATIVE_WORDS = ["not", "no", "never", "avoid", "without", "dont", "don t", "cannot", "can t", "won t", "wouldn t"]


@dataclass
class Interest:
    """One preference after it has been read into concepts."""
    concepts: list[str]
    weight: float
    said: str               # the volunteer's own words
    to_avoid: bool = False  # True for "not in a group", "I'd rather avoid teams" and so on


def read_interests(preferences: list[Preference], concept_map: ConceptMap):
    """Turn preferences into interests.

    Returns the interests and a list of notes. The notes say how each
    preference was read, or that it could not be read, so nothing is dropped
    without a trace.
    """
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

        notes.append(_describe_reading(preference, liked, disliked, concept_map))

    return interests, notes


def split_on_negative(text: str) -> tuple[str, str]:
    """Split "one to one, not in a group" into "one to one" and "not in a group".

    Everything after the first negative word counts as unwanted. A negative
    that describes the people being helped is skipped, so "help people who
    can't get online" still reads as wanting digital support.
    """
    padded = f" {normalise(text)} "

    positions = []
    for word in NEGATIVE_WORDS:
        for found in re.finditer(f" {re.escape(word)} ", padded):
            if not _describes_someone_else(padded[: found.start()]):
                positions.append(found.start())

    if not positions:
        return text, ""

    cut = min(positions)
    return padded[:cut], padded[cut:]


def _describes_someone_else(text_before: str) -> bool:
    """True for "people who", "people who are", "anyone that does" and so on."""
    return re.search(r"\b(?:who|that|which)(?: are| is| do| does)?$", text_before) is not None


def _concepts_in(preference: Preference, concept_map: ConceptMap):
    wanted_part, unwanted_part = split_on_negative(preference.text)
    liked = list(concept_map.find_concepts(wanted_part))
    disliked = [c for c in concept_map.find_concepts(unwanted_part) if c not in liked]
    return liked, disliked


def _describe_reading(preference, liked, disliked, concept_map) -> str:
    parts = []
    if liked:
        parts.append(" + ".join(concept_map.label(c) for c in liked))
    if disliked:
        parts.append("avoiding " + " + ".join(concept_map.label(c) for c in disliked))

    return f"'{preference.text}' read as {', '.join(parts)} (weight {preference.weight:g})."
