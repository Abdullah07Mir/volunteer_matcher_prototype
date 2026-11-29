"""The web form's values, and how they become a Volunteer.

The form can be filled from a case file, from what the browser posted, or
from a reading of the volunteer's own words. In every case it is turned into a
Volunteer the same way, so the matcher sees no difference between them.
Checking the values is left to the matcher's own validation, so the rules live
in one place.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from matcher import Verification, Volunteer, volunteer_from_dict
from matcher.models import IMPORTANCE, read_json

from .notes import Note, replace_notes
from .statement_reader import StatementReading

CLEARANCE = "safeguarding_clearance"
INTEREST_BOXES = 4

CLEARANCE_CHOICES = {
    "yes": "Has one",
    "no": "Does not have one",
    "unknown": "Not sure",
    "not_said": "Not mentioned",
}


@dataclass
class VolunteerForm:
    """Everything on the page. The coordinator-only part is kept apart when it is turned into data."""
    volunteer_id: str = "web_volunteer"
    name: str = "Your volunteer"
    statement: str = ""
    notes: list[Note] = field(default_factory=list)  # how the input was entered, shown with the results
    days: list[str] = field(default_factory=list)
    times: list[str] = field(default_factory=list)
    online: bool = False
    in_person: bool = True
    max_miles: str = ""
    clearance_held: str = "not_said"                                  # what the volunteer says
    clearance_verified_for: list[str] = field(default_factory=list)  # coordinator only: role ids
    interests: list[tuple[str, str]] = field(default_factory=list)   # (their words, importance)
    compare: bool = False

    @classmethod
    def from_case_file(cls, path, verifications=()) -> "VolunteerForm":
        """Fill the form from a volunteer's file, plus any coordinator records about that volunteer."""
        data = read_json(path)
        availability = data.get("availability", {})
        travel = data.get("travel", {})
        max_miles = travel.get("max_miles")
        volunteer_id = str(data.get("id", "web_volunteer"))
        verified_roles = [v.role_id for v in verifications
                          if v.volunteer_id == volunteer_id and v.credential == CLEARANCE]

        interests = []
        for preference in data.get("preferences", []):
            interests.append((preference["text"], _importance_name(preference.get("weight", 2))))

        return cls(
            volunteer_id=volunteer_id,
            name=data.get("name", "Volunteer"),
            statement=data.get("statement", ""),
            notes=[Note.from_case_file(item) for item in data.get("notes", [])],
            days=availability.get("days", []),
            times=availability.get("times", []),
            online=bool(travel.get("online_ok")),
            in_person=bool(travel.get("in_person_ok", True)),
            max_miles="" if max_miles is None else f"{max_miles:g}",
            clearance_held=data.get("credentials", {}).get(CLEARANCE, "not_said"),
            clearance_verified_for=verified_roles,
            interests=interests,
        )

    @classmethod
    def from_posted_fields(cls, fields: dict) -> "VolunteerForm":
        """fields is what urllib.parse.parse_qs gives for the posted form."""
        def value(key: str, default: str = "") -> str:
            return fields.get(key, [default])[0].strip()

        interests = []
        for i in range(INTEREST_BOXES):
            text = value(f"interest_{i}")
            if text:
                interests.append((text, value(f"importance_{i}", "medium")))

        # A checkbox that is not ticked is simply missing from the posted fields.
        return cls(
            volunteer_id=value("volunteer_id", "web_volunteer"),
            statement=value("statement"),
            notes=[Note.decode(value) for value in fields.get("note", [])],
            days=fields.get("days", []),
            times=fields.get("times", []),
            online="online" in fields,
            in_person="in_person" in fields,
            max_miles=value("max_miles"),
            clearance_held=value("clearance_held", "not_said"),
            clearance_verified_for=fields.get("verified_for", []),
            interests=interests,
            compare="compare" in fields,
        )

    def to_volunteer(self) -> tuple[Volunteer, list[str]]:
        """Build a Volunteer. Also returns any problem reading the form itself."""
        problems = []

        max_miles = None
        if self.max_miles:
            try:
                max_miles = float(self.max_miles)
            except ValueError:
                problems.append(f"Furthest travel must be a number of miles, or left empty. Got '{self.max_miles}'.")

        credentials = {}
        if self.clearance_held != "not_said":
            credentials[CLEARANCE] = self.clearance_held

        preferences = []
        for text, importance in self.interests:
            preferences.append({"text": text, "weight": IMPORTANCE.get(importance, 2)})

        volunteer = volunteer_from_dict({
            "id": self.volunteer_id,
            "name": self.name,
            "statement": self.statement,
            "availability": {"days": self.days, "times": self.times},
            "travel": {"online_ok": self.online, "in_person_ok": self.in_person, "max_miles": max_miles},
            "credentials": credentials,
            "preferences": preferences,
            "notes": [note.text for note in self.notes] or ["Entered directly in the form."],
        })
        return volunteer, problems


    def to_verifications(self) -> list[Verification]:
        """The coordinator-only part of the form, as restricted records. Never part of the Volunteer."""
        return [Verification(self.volunteer_id, CLEARANCE, role_id) for role_id in self.clearance_verified_for]

    def fill_from(self, reading: StatementReading) -> None:
        """Copy in every value the reading found. Anything it did not find is left as it was.

        This is what lets someone write everything, fill in everything by hand,
        or do some of each.
        """
        if reading.days:
            self.days = reading.days.value
        if reading.times:
            self.times = reading.times.value
        if reading.online_ok:
            self.online = reading.online_ok.value
        if reading.in_person_ok:
            self.in_person = reading.in_person_ok.value
        if reading.max_miles:
            self.max_miles = f"{reading.max_miles.value:g}"
        if reading.clearance_held:
            # Only what the volunteer says changes. Coordinator records are never touched by text.
            self.clearance_held = reading.clearance_held.value

        new_notes = reading.notes()
        if reading.interests:
            self.interests = [interest.value for interest in reading.interests][:INTEREST_BOXES]
            if len(reading.interests) > INTEREST_BOXES:
                new_notes.append(Note(("interests",), f"The statement had more than {INTEREST_BOXES} interests. "
                                                      f"Only the first {INTEREST_BOXES} were used."))

        self.notes = replace_notes(self.notes, new_notes, refilled=set(reading.found_fields()))


def _importance_name(weight) -> str:
    for name, value in IMPORTANCE.items():
        if value == weight:
            return name
    return "medium"
