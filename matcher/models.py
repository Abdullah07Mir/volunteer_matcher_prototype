"""Data classes for opportunities and volunteers, and loading them from JSON."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Optional

PASS = "pass"
FAIL = "fail"
UNKNOWN = "unknown"  # we don't have the fact, so we don't guess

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
    day: Optional[str] = None
    time: Optional[str] = None              # "daytime" or "evening"
    mode: Optional[str] = None              # "online" or "in_person"
    distance_miles: Optional[float] = None  # None = not recorded
    requirements: list[str] = field(default_factory=list)
    when_where: str = ""                    # original wording from the record
    requirement_text: str = ""

    @property
    def full_text(self) -> str:
        return f"{self.title}. {self.description}"


@dataclass
class Preference:
    text: str
    weight: float = 1.0


@dataclass
class Volunteer:
    # Only what the volunteer says. Coordinator checks are kept separately (restricted.py).
    name: str
    days: list[str]
    times: list[str]
    online_ok: bool
    in_person_ok: bool
    max_travel_miles: Optional[float]
    credentials: dict[str, str]  # e.g. {"safeguarding_clearance": "yes"}
    preferences: list[Preference]
    statement: str = ""
    notes: list[str] = field(default_factory=list)
    id: str = ""


@dataclass
class Check:
    name: str
    status: str
    detail: str           # shown to the volunteer
    source: str
    to_confirm: str = ""  # shown to the coordinator when status is UNKNOWN


class InputError(ValueError):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


def load_opportunities(path) -> list[Opportunity]:
    data = read_json_object(path, "a list of opportunities")
    if "opportunities" not in data:
        raise InputError([f"{path} has no \"opportunities\" list."])
    opportunities = []
    for number, record in enumerate(data["opportunities"], start=1):
        try:
            opportunities.append(Opportunity(**record))
        except TypeError as error:
            raise InputError([f"Opportunity {number} in {path} has a missing or unknown field: {error}"])
    return opportunities


def load_volunteer(path) -> Volunteer:
    return volunteer_from_dict(read_json_object(path, "one volunteer's details"))


def volunteer_from_dict(data: dict) -> Volunteer:
    availability = data.get("availability", {})
    travel = data.get("travel", {})

    preferences = []
    for item in as_list(data.get("preferences")):
        if isinstance(item, dict):
            preferences.append(Preference(text=item.get("text", ""), weight=item.get("weight", 1)))
        else:
            preferences.append(Preference(text=str(item)))

    credentials = {}
    for name, item in data.get("credentials", {}).items():
        if isinstance(item, dict) and item.get("verified_for"):
            raise InputError([
                f"The volunteer's own details say their {name.replace('_', ' ')} is verified. Verification "
                f"can only come from coordinator records (data/restricted/verifications.json)."
            ])
        credentials[name] = item.get("held", "unknown") if isinstance(item, dict) else item

    return Volunteer(
        name=data.get("name", "Volunteer"),
        days=[short_day(day) for day in as_list(availability.get("days"))],
        times=[str(time).strip().lower() for time in as_list(availability.get("times"))],
        online_ok=bool(travel.get("online_ok", False)),
        in_person_ok=bool(travel.get("in_person_ok", True)),
        max_travel_miles=travel.get("max_miles"),
        credentials=credentials,
        preferences=preferences,
        statement=data.get("statement", ""),
        notes=[note_text(note) for note in data.get("notes", [])],
        id=str(data.get("id", "")),
    )


def as_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def note_text(note) -> str:
    # case files store notes as {"about": [...], "text": ...}
    return note["text"] if isinstance(note, dict) else str(note)


def short_day(day) -> str:
    """'monday' or 'MON' -> 'Mon'. Anything unrecognised is returned as is for validation to catch."""
    text = str(day).strip()
    short = text[:3].title()
    return short if short in DAY_NAMES and DAY_NAMES[short].lower().startswith(text.lower()) else text


def read_json(path):
    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        raise InputError([f"Could not find the file {path}."])
    except json.JSONDecodeError as error:
        raise InputError([f"{path} is not valid JSON: {error.msg} at line {error.lineno}, column {error.colno}. "
                          f"Check for a missing comma, bracket or quote mark."])


def read_json_object(path, what: str) -> dict:
    data = read_json(path)
    if not isinstance(data, dict):
        raise InputError([f"{path} should contain {what} in curly brackets {{ }}, like the example files."])
    return data
