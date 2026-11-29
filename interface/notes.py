"""Notes on how the input was entered. Each note knows which fields it explains,
so it can be replaced when one of those fields is filled again.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Note:
    about: tuple[str, ...]  # the form fields this note explains, e.g. ("days", "times")
    text: str

    @classmethod
    def from_case_file(cls, item) -> "Note":
        if isinstance(item, dict):
            return cls(tuple(item.get("about", [])), item["text"])
        return cls((), str(item))

    def encode(self) -> str:
        # stored in a hidden form field so notes survive between page loads
        return " ".join(self.about) + "|" + self.text

    @classmethod
    def decode(cls, value: str) -> "Note":
        if "|" not in value:
            return cls((), value)
        about, _, text = value.partition("|")
        return cls(tuple(about.split()), text)


def replace_notes(old: list[Note], new: list[Note], refilled: set[str]) -> list[Note]:
    kept = [note for note in old if not refilled.intersection(note.about)]
    return kept + [note for note in new if note not in kept]
