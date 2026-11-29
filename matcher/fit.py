"""Scores how well a role matches the volunteer's interests. Requirements are in checks.py."""

from __future__ import annotations

from dataclasses import dataclass, field

from .concepts import ConceptMap
from .interests import Interest


@dataclass
class Fit:
    score: float = 0.0  # share of the interest weight this role covers, 0 to 1
    matched: list[tuple[str, str]] = field(default_factory=list)         # (wanted, phrase in listing)
    missing: list[str] = field(default_factory=list)
    conflicts: list[tuple[str, str, str]] = field(default_factory=list)  # (wanted, found instead, phrase)
    avoided: list[tuple[str, str]] = field(default_factory=list)
    judged: bool = True  # False if there were no interests to compare with


def score_fit(role_concepts: dict[str, str], interests: list[Interest], concept_map: ConceptMap) -> Fit:
    if not interests:
        return Fit(score=0.5, judged=False)

    fit = Fit()
    earned = 0.0

    for interest in interests:
        # "one to one help with online banking" is two ideas, so each gets half the weight
        share = interest.weight / len(interest.concepts)

        for concept in interest.concepts:
            label = concept_map.label(concept)
            in_listing = concept in role_concepts

            if interest.to_avoid:
                # only take points off - not having it shouldn't make a role look like a good fit
                if in_listing:
                    earned -= share
                    add_once(fit.avoided, (label, role_concepts[concept]))
            elif in_listing:
                earned += share
                add_once(fit.matched, (label, role_concepts[concept]))
            else:
                add_once(fit.missing, label)
                _add_conflicts(concept, label, role_concepts, concept_map, fit)

    possible = sum(interest.weight for interest in interests if not interest.to_avoid)

    if possible > 0:
        fit.score = round(max(earned, 0.0) / possible, 2)
    elif fit.avoided:
        fit.score = 0.0
    else:
        fit.score = 0.5
        fit.judged = False

    return fit


def _add_conflicts(concept, label, role_concepts, concept_map, fit) -> None:
    # e.g. volunteer wants one to one, listing says group session
    for opposite in sorted(concept_map.conflicts_with(concept)):
        if opposite in role_concepts:
            add_once(fit.conflicts, (label, concept_map.label(opposite), role_concepts[opposite]))


def add_once(items: list, item) -> None:
    if item not in items:
        items.append(item)
