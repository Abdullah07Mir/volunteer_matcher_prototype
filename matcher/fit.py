"""How well a role matches what the volunteer would like to do.

Only interests are scored here. Hard requirements are handled in checks.py,
so a role can never score its way past a failed check.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .concepts import ConceptMap
from .interests import Interest


@dataclass
class Fit:
    score: float = 0.0  # 0 to 1: the share of the volunteer's interest weight this role covers
    matched: list[tuple[str, str]] = field(default_factory=list)         # (wanted, phrase in listing)
    missing: list[str] = field(default_factory=list)                     # wanted, but not mentioned
    conflicts: list[tuple[str, str, str]] = field(default_factory=list)  # (wanted, listing has instead, phrase)
    avoided: list[tuple[str, str]] = field(default_factory=list)         # (to avoid, phrase in listing)
    judged: bool = True  # False when there was nothing to judge against


def score_fit(role_concepts: dict[str, str], interests: list[Interest], concept_map: ConceptMap) -> Fit:
    """Score one role against the volunteer's interests.

    role_concepts is what concept_map.find_concepts() found in the listing.
    """
    if not interests:
        return Fit(score=0.5, judged=False)

    fit = Fit()
    earned = 0.0

    for interest in interests:
        # A sentence can mention more than one thing, such as "one to one help with
        # online banking". Its weight is shared out, so a role that covers half of
        # it gets half the credit.
        share = interest.weight / len(interest.concepts)

        for concept in interest.concepts:
            label = concept_map.label(concept)
            in_listing = concept in role_concepts

            if interest.to_avoid:
                # Having something to avoid takes credit away. Not having it earns
                # nothing, or every role without a group would look like a good fit.
                if in_listing:
                    earned -= share
                    add_once(fit.avoided, (label, role_concepts[concept]))
            elif in_listing:
                earned += share
                add_once(fit.matched, (label, role_concepts[concept]))
            else:
                add_once(fit.missing, label)
                _note_conflicts(concept, label, role_concepts, concept_map, fit)

    possible = sum(interest.weight for interest in interests if not interest.to_avoid)

    if possible > 0:
        fit.score = round(max(earned, 0.0) / possible, 2)
    elif fit.avoided:
        fit.score = 0.0  # the volunteer only said what to avoid, and this role has it
    else:
        fit.score = 0.5  # the volunteer only said what to avoid, and this role has none of it
        fit.judged = False

    return fit


def _note_conflicts(concept, label, role_concepts, concept_map, fit) -> None:
    """Record when the listing points the other way.

    A group session when the volunteer asked for one to one is more useful to
    report than just "one to one not found".
    """
    for opposite in sorted(concept_map.conflicts_with(concept)):
        if opposite in role_concepts:
            add_once(fit.conflicts, (label, concept_map.label(opposite), role_concepts[opposite]))


def add_once(items: list, item) -> None:
    if item not in items:
        items.append(item)
