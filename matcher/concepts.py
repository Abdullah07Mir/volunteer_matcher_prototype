"""Concept map: links different wordings ("one to one", "individually") to the same idea.

The phrases live in data/concepts.json so they can be edited without touching code.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import read_json_object


@dataclass
class ConceptMap:
    labels: dict[str, str]
    phrases: dict[str, list[str]]
    conflicts: dict[str, set[str]]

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
        """Returns {concept: phrase that matched}, so explanations can quote the words."""
        padded = f" {normalise(text)} "
        found = {}

        for concept, phrases in self.phrases.items():
            for phrase in phrases:
                # padding stops "class" matching "classic"; the extra "s" handles plurals
                if f" {phrase} " in padded or f" {phrase}s " in padded:
                    found[concept] = phrase
                    break

        return found


def normalise(text: str) -> str:
    text = text.lower().replace("-", " ")
    text = re.sub(r"[^\w\s:]", " ", text)
    return re.sub(r"\s+", " ", text).strip()
