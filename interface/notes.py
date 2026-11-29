"""Notes on how a volunteer's details were entered.

Each note records which form fields it explains. When a field is filled again,
for example from a new piece of text, older notes about that field are out of
date and are dropped. That keeps the notes shown with the results free of
repeats and of explanations that no longer apply.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Note:
    about: tuple[str, ...]  # the form fields this note explains, e.g. ("days", "times")
    text: str

    @classmethod
    def from_case_file(cls, item) -> "Note":
        """Case files write notes as {"about": [...], "text": "..."}. Plain text is also accepted."""
        if isinstance(item, dict):
            return cls(tuple(item.get("about", [])), item["text"])
        return cls((), str(item))

    def encode(self) -> str:
        """For a hidden form field, so notes survive from one page to the next."""
        return " ".join(self.about) + "|" + self.text

    @classmethod
    def decode(cls, value: str) -> "Note":
        if "|" not in value:
            return cls((), value)
        about, _, text = value.partition("|")
        return cls(tuple(about.split()), text)


def replace_notes(old: list[Note], new: list[Note], refilled: set[str]) -> list[Note]:
    """Drop old notes about any field that was just filled again, then add the new ones."""
    kept = [note for note in old if not refilled.intersection(note.about)]
    return kept + [note for note in new if note not in kept]
