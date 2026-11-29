"""Matching on meaning rather than exact wording.

People describe the same activity in different ways. A volunteer says "one to
one" and a listing says "individually". Both are run through the same concept
map, so they are compared as concepts rather than as words.

The map is a hand-written list of phrases in data/concepts.json. That keeps it
easy to read and correct, and every match can be traced back to the words that
caused it. The downside is that it only knows the phrases it has been given.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import read_json_object


@dataclass
class ConceptMap:
    labels: dict[str, str]          # concept -> readable name
    phrases: dict[str, list[str]]   # concept -> phrases that point to it
    conflicts: dict[str, set[str]]  # concept -> concepts that point the other way

    @classmethod
    def from_file(cls, path) -> "ConceptMap":
        return cls.from_dict(read_json_object(path, "the concept map"))

    @classmethod
    def from_dict(cls, data: dict) -> "ConceptMap":
        labels = {}
        phrases = {}
        for concept, entry in data["concepts"].items():
            labels[concept] = entry["label"]
            phrases[concept] = [normalise(phrase) for phrase in entry["phrases"]]

        # Conflicts work both ways: if one to one conflicts with group work,
        # group work also conflicts with one to one.
        conflicts = {}
        for first, second in data.get("conflicts", []):
            conflicts.setdefault(first, set()).add(second)
            conflicts.setdefault(second, set()).add(first)

        return cls(labels, phrases, conflicts)

    def label(self, concept: str) -> str:
        return self.labels.get(concept, concept.replace("_", " "))

    def conflicts_with(self, concept: str) -> set[str]:
        return self.conflicts.get(concept, set())

    def find_concepts(self, text: str) -> dict[str, str]:
        """Return each concept the text mentions, with the phrase that matched.

        The phrase is kept so that an explanation can quote the actual words.
        """
        padded = f" {normalise(text)} "
        found = {}

        for concept, phrases in self.phrases.items():
            for phrase in phrases:
                # The spaces stop "class" matching inside "classic". Allowing an
                # extra "s" lets "computer" match "computers".
                if f" {phrase} " in padded or f" {phrase}s " in padded:
                    found[concept] = phrase
                    break

        return found


def normalise(text: str) -> str:
    """Lower case, hyphens to spaces, punctuation removed, single spaces."""
    text = text.lower().replace("-", " ")
    text = re.sub(r"[^\w\s:]", " ", text)
    return re.sub(r"\s+", " ", text).strip()
