"""The basic records the matcher works with, and how to load them.

An Opportunity holds only what the organisation's record says. Anything we
work out from it, such as activity tags, is kept separately so the two are
never confused. Volunteer details are loaded on their own, because on a real
platform personal data and organisation data would be stored apart.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Optional

# The three results a hard check can give. UNKNOWN is how the matcher says
# "I do not have this fact" instead of guessing.
PASS = "pass"
FAIL = "fail"
UNKNOWN = "unknown"

# How important an interest is, as a number used for scoring.
IMPORTANCE = {"high": 3, "medium": 2, "low": 1}

DAY_NAMES = {
    "Mon": "Monday",
    "Tue": "Tuesday",
    "Wed": "Wednesday",
    "Thu": "Thursday",
    "Fri": "Friday",
    "Sat": "Saturday",
    "Sun": "Sunday",
}


@dataclass
class Opportunity:
    id: str
    title: str
    description: str
    day: Optional[str] = None               # "Mon", "Tue" and so on
    time: Optional[str] = None              # "daytime" or "evening"
    mode: Optional[str] = None              # "online" or "in_person"
    distance_miles: Optional[float] = None  # None means the record does not say
    requirements: list[str] = field(default_factory=list)
    when_where: str = ""                    # the record's original wording
    requirement_text: str = ""              # the record's original wording

    @property
    def full_text(self) -> str:
        return f"{self.title}. {self.description}"


@dataclass
class Preference:
    """Something the volunteer would like to do, in their own words."""
    text: str
    weight: float = 1.0


@dataclass
class Credential:
    """A check such as a safeguarding clearance.

    Holding a clearance is not enough on its own. It has to be verified for the
    specific role, because a clearance that covers one kind of work may not
    cover another. On a real platform the verified_for list would come from the
    coordinator's restricted records, not from the volunteer's own profile.
    """
    held: str = "unknown"  # "yes", "no" or "unknown"
    verified_for: list[str] = field(default_factory=list)  # ids of roles a coordinator has checked it for


@dataclass
class Volunteer:
    name: str
    days: list[str]
    times: list[str]
    online_ok: bool
    in_person_ok: bool
    max_travel_miles: Optional[float]
    credentials: dict[str, Credential]  # e.g. {"safeguarding_clearance": Credential(held="yes")}
    preferences: list[Preference]
    statement: str = ""          # what the volunteer said, kept for reference
    notes: list[str] = field(default_factory=list)  # how the statement became these fields


@dataclass
class Check:
    """The result of one hard check on one opportunity."""
    name: str
    status: str           # PASS, FAIL or UNKNOWN
    detail: str           # the reason, written for the volunteer
    source: str           # where the fact came from
    to_confirm: str = ""  # for UNKNOWN only: what a coordinator needs to find out


class InputError(ValueError):
    """Raised when input cannot be used. Holds every problem found, not just the first."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


def load_opportunities(path) -> list[Opportunity]:
    data = read_json(path)
    opportunities = []
    for number, record in enumerate(data["opportunities"], start=1):
        try:
            opportunities.append(Opportunity(**record))
        except TypeError as error:
            raise InputError([f"Opportunity {number} in {path} has a missing or unknown field: {error}"])
    return opportunities


def load_volunteer(path) -> Volunteer:
    return volunteer_from_dict(read_json(path))


def volunteer_from_dict(data: dict) -> Volunteer:
    availability = data.get("availability", {})
    travel = data.get("travel", {})

    preferences = []
    for item in data.get("preferences", []):
        preferences.append(Preference(text=item.get("text", ""), weight=item.get("weight", 1)))

    credentials = {}
    for name, item in data.get("credentials", {}).items():
        credentials[name] = Credential(
            held=item.get("held", "unknown"),
            verified_for=list(item.get("verified_for", [])),
        )

    return Volunteer(
        name=data.get("name", "Volunteer"),
        days=[short_day(day) for day in availability.get("days", [])],
        times=[str(time).strip().lower() for time in availability.get("times", [])],
        online_ok=bool(travel.get("online_ok", False)),
        in_person_ok=bool(travel.get("in_person_ok", True)),
        max_travel_miles=travel.get("max_miles"),
        credentials=credentials,
        preferences=preferences,
        statement=data.get("statement", ""),
        notes=[note_text(note) for note in data.get("notes", [])],
    )


def note_text(note) -> str:
    """A note can be plain text, or {"about": [fields], "text": ...} as in the case files.

    The matcher only needs the text. The "about" part is used by the web form,
    so that a note can be replaced when the field it explains is filled again.
    """
    return note["text"] if isinstance(note, dict) else str(note)


def short_day(day) -> str:
    """Turn 'monday', 'Mon' or 'MONDAY' into 'Mon'. Anything else is left for validation to report."""
    text = str(day).strip()
    short = text[:3].title()
    return short if short in DAY_NAMES and DAY_NAMES[short].lower().startswith(text.lower()) else text


def read_json(path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)
