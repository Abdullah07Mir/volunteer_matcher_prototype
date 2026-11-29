"""Reading a volunteer's own description and suggesting values for the form.

This sits in front of the matcher and is not part of it. It only suggests:

  - every value it finds is shown with the words it came from,
  - anything it cannot find is left alone and flagged, never guessed,
  - nothing is matched until a person has checked the form.

It reads with simple rules rather than a language model, so it runs without an
account or API key and every reading can be traced. The cost is that it only
understands the patterns written here, which is why the person always checks.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from matcher.checks import miles as miles_text
from matcher.concepts import ConceptMap
from matcher.models import DAY_NAMES

from .notes import Note

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
WEEKEND = ["Sat", "Sun"]
ALL_DAYS = list(DAY_NAMES)

# Full names, plurals and common short forms. "sat" and "sun" are left out on
# purpose, because "I sat" and "the sun" would be misread.
DAY_WORDS = {
    "monday": "Mon", "mon": "Mon",
    "tuesday": "Tue", "tue": "Tue", "tues": "Tue",
    "wednesday": "Wed", "wed": "Wed", "weds": "Wed",
    "thursday": "Thu", "thu": "Thu", "thur": "Thu", "thurs": "Thu",
    "friday": "Fri", "fri": "Fri",
    "saturday": "Sat",
    "sunday": "Sun",
}

NUMBER_WORDS = {
    "half a": 0.5, "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "fifteen": 15, "twenty": 20,
}

# Words that turn the rest of a clause into "not this", as in "except Fridays".
NEGATIVE = r"\b(?:except|apart from|not|no|never|can't|cannot|can not|don't|won't|unable to)\b"

CLEARANCE_WORDS = r"\b(?:safeguarding|dbs|clearance|background check|disclosure)\b"

# Lower importance for interests that come with words like these.
MEDIUM_WORDS = ["ideally", "if possible", "preferably", "would be nice", "a bonus", "if i can"]
LOW_WORDS = ["maybe", "not essential", "don't mind", "not fussed"]

FIELD_NAMES = {
    "days": "days free",
    "times": "times free",
    "online_ok": "whether they can volunteer online",
    "in_person_ok": "whether they can volunteer in person",
    "max_miles": "furthest travel",
    "clearance_held": "safeguarding clearance",
    "interests": "interests",
}


@dataclass
class Found:
    value: object
    words: str  # the part of the statement the value came from


@dataclass
class StatementReading:
    days: Optional[Found] = None
    times: Optional[Found] = None
    online_ok: Optional[Found] = None
    in_person_ok: Optional[Found] = None
    max_miles: Optional[Found] = None
    clearance_held: Optional[Found] = None
    interests: list[Found] = field(default_factory=list)  # value is (their words, importance)
    remarks: list[str] = field(default_factory=list)       # shown on the page when the text is read

    def found_fields(self) -> list[str]:
        found = [name for name in FIELD_NAMES if name != "interests" and getattr(self, name)]
        if self.interests:
            found.append("interests")
        return found

    def not_found(self) -> list[str]:
        return [label for name, label in FIELD_NAMES.items() if name not in self.found_fields()]

    def notes(self) -> list[Note]:
        """One note per piece of the statement, saying what it was read as.

        A piece that filled two fields gives one note, not two. "I can only
        volunteer on weekday evenings" covers both days and times.
        """
        fields_by_words = {}
        for name in FIELD_NAMES:
            found = getattr(self, name) if name != "interests" else None
            if found:
                fields_by_words.setdefault(found.words, []).append(name)

        notes = []
        for words, names in fields_by_words.items():
            meaning = " and ".join(describe(name, getattr(self, name).value) for name in names)
            notes.append(Note(tuple(names), f"From the statement, '{words}' was read as: {meaning}."))

        # Each interest and its weight is already listed under "How the interests
        # were read". The only thing to add here is why an interest got less weight.
        for interest in self.interests:
            text, importance = interest.value
            cue = importance_cue(interest.words)
            if cue:
                notes.append(Note(("interests",), f"From the statement, '{cue}' was read as lowering "
                                                  f"the importance of '{text}' to {importance}."))

        return notes


def read_statement(statement: str, concept_map: ConceptMap) -> StatementReading:
    reading = StatementReading()
    clauses = split_into_clauses(statement)

    _read_days_and_times(clauses, reading)
    _read_online_and_in_person(clauses, reading)
    _read_clearance(clauses, reading)
    _read_interests(clauses, concept_map, reading)
    return reading


def split_into_clauses(statement: str) -> list[str]:
    """Break the statement at full stops, commas and "but".

    "Online is fine, but I can't travel more than three miles" becomes two
    clauses, so each can be read on its own.
    """
    statement = statement.replace("’", "'").replace("‘", "'")
    clauses = []
    # A full stop inside a number, as in "2.5 miles", does not end a sentence.
    for sentence in re.split(r"[!?;\n]+|\.(?!\d)", statement):
        for clause in re.split(r",|\bbut\b", sentence):
            clause = clause.strip()
            if clause:
                clauses.append(clause)
    return clauses


# ---- days and times ----------------------------------------------------------

def _read_days_and_times(clauses: list[str], reading: StatementReading) -> None:
    free_days, not_days, day_words = [], [], []
    free_times, not_times, time_words = [], [], []

    for clause in clauses:
        wanted_part, unwanted_part = _split_at_negative(clause.lower())

        days_yes, days_no = _days_in(wanted_part), _days_in(unwanted_part)
        times_yes, times_no = _times_in(wanted_part), _times_in(unwanted_part)

        free_days += days_yes
        not_days += days_no
        free_times += times_yes
        not_times += times_no
        if days_yes or days_no:
            day_words.append(clause)
        if times_yes or times_no:
            time_words.append(clause)

    # Only fill a field from what the volunteer says they CAN do. "I can't do
    # Mondays" on its own says nothing about which days they are free.
    days = [d for d in ALL_DAYS if d in free_days and d not in not_days]
    if days:
        reading.days = Found(days, "; ".join(day_words))
    elif not_days:
        reading.remarks.append("The statement says which days do not work, but not which days do, so days were left for you to fill in.")

    times = [t for t in ["daytime", "evening"] if t in free_times and t not in not_times]
    if times:
        reading.times = Found(times, "; ".join(time_words))
    elif not_times:
        reading.remarks.append("The statement says which times do not work, but not which times do, so times were left for you to fill in.")


def _days_in(text: str) -> list[str]:
    days = []
    text = text.replace("-", " to ")

    if re.search(r"\bweek ?days?\b|\bweek ?nights?\b|\bduring the week\b", text):
        days += WEEKDAYS
    if re.search(r"\bweekends?\b", text):
        days += WEEKEND
    if re.search(r"\b(?:any|every) ?day\b|\ball week\b|\b(?:7|seven) days\b"
                 r"|\bevery (?:evening|night|morning|afternoon)s?\b", text):
        days += ALL_DAYS

    # Ranges such as "Monday to Thursday" or "mon-fri".
    for start, end in re.findall(r"\b([a-z]+?)s?\s+(?:to|through|till|until)\s+([a-z]+?)s?\b", text):
        if start in DAY_WORDS and end in DAY_WORDS:
            first, last = ALL_DAYS.index(DAY_WORDS[start]), ALL_DAYS.index(DAY_WORDS[end])
            days += ALL_DAYS[first:last + 1]

    for word in re.findall(r"[a-z]+", text):
        singular = word[:-1] if word.endswith("s") and word[:-1] in DAY_WORDS else word
        if singular in DAY_WORDS:
            days.append(DAY_WORDS[singular])

    return days


def _times_in(text: str) -> list[str]:
    times = []
    if re.search(r"\bevenings?\b|\bafter work\b|\bnights?\b|\bweek ?nights?\b", text):
        times.append("evening")
    # "after 6pm" or "after 5" means evening. "before 5pm" means daytime.
    for word, hour in re.findall(r"\b(after|before|from)\s+(\d{1,2})(?::\d\d)?\s*(?:pm|p\.m\.)?\b", text):
        if word in ("after", "from") and 5 <= int(hour) <= 11:
            times.append("evening")
        elif word == "before" and 1 <= int(hour) <= 6:
            times.append("daytime")
    if re.search(r"\bmornings?\b|\bafternoons?\b|\bday ?times?\b|\bduring the day\b|\blunch ?times?\b", text):
        times.append("daytime")
    if re.search(r"\bany ?time\b|\ball day\b", text):
        times += ["daytime", "evening"]
    return times


# ---- online and in person ------------------------------------------------------

def _read_online_and_in_person(clauses: list[str], reading: StatementReading) -> None:
    for clause in clauses:
        text = clause.lower()

        if re.search(r"\b(?:online only|only online|only remotely)\b"
                     r"|\bonly (?:do|volunteer|work|help)(?: it)? (?:online|remotely)\b", text):
            reading.online_ok = Found(True, clause)
            reading.in_person_ok = Found(False, clause)
            continue
        if re.search(r"\b(?:in person only|only in person)\b", text):
            reading.online_ok = Found(False, clause)
            reading.in_person_ok = Found(True, clause)
            continue

        online = _online_said(text)
        if online is not None:
            reading.online_ok = Found(online, clause)

        in_person = _in_person_said(text)
        if in_person is not None:
            reading.in_person_ok = Found(in_person, clause)

        distance = _miles_in(text)
        if distance is not None and not re.search(NEGATIVE + r".{0,15}\btravel\b.*\bat all\b", text):
            reading.max_miles = Found(distance, clause)
            # Giving a travel limit means they can travel, so in person is possible.
            if reading.in_person_ok is None:
                reading.in_person_ok = Found(True, clause)


def _online_said(text: str) -> Optional[bool]:
    """True, False, or None when the clause says nothing about volunteering online.

    Only phrases about how the volunteer works count. "Help people get online"
    is an interest, not a statement about volunteering online.
    """
    if not re.search(r"\b(?:online|remotely|remote)\b|\bfrom home\b", text):
        return None

    said_no = (
        re.search(r"\b(?:no longer|not|can't|cannot|can not|unable to|won't|don't want to)\s+"
                  r"(?:\w+\s+){0,2}?(?:volunteer|work|do|help out|meet)\s+(?:it\s+)?(?:online|remotely)\b", text)
        or re.search(r"\b(?:online|remote)\s+(?:is not|isn't|won't be|wouldn't be|is no longer)\b", text)
        or re.search(r"\b(?:not|no) online\b", text)
    )
    if said_no:
        return False

    said_yes = (
        re.search(r"\b(?:online|remote)\s+(?:is|would be|works|is also)\s+"
                  r"(?:fine|ok|okay|good|great|possible|an option|no problem)\b", text)
        or re.search(r"\b(?:volunteer|work|help out|help|meet)\s+(?:online|remotely)\b", text)
        or re.search(r"\b(?:volunteer|work|help)\s+from home\b", text)
        or re.search(r"\b(?:online|remotely|remote) or in person\b|\bin person or (?:online|remotely)\b", text)
    )
    return True if said_yes else None


def _in_person_said(text: str) -> Optional[bool]:
    if not re.search(r"\bin person\b|\bface to face\b", text):
        return None
    if re.search(NEGATIVE + r".{0,20}\b(?:in person|face to face)\b", text):
        return False
    return True


def _miles_in(text: str) -> Optional[float]:
    numbers = "|".join(sorted((re.escape(word) for word in NUMBER_WORDS), key=len, reverse=True))
    found = re.search(rf"\b(\d+(?:\.\d+)?|{numbers})\s*(?:-\s*)?(?:miles?|mi)\b", text)
    if not found:
        return None
    number = found.group(1)
    return float(number) if number[0].isdigit() else float(NUMBER_WORDS[number])


# ---- safeguarding clearance ----------------------------------------------------

def _read_clearance(clauses: list[str], reading: StatementReading) -> None:
    for clause in clauses:
        text = clause.lower()
        if not re.search(CLEARANCE_WORDS, text):
            continue

        unsure = re.search(r"\b(?:don't know|do not know|not sure|unsure|no idea|whether|if)\b", text)
        says_no = re.search(r"\b(?:don't have|do not have|haven't got|have not got|haven't had|never had|no)\b", text)
        has_one = re.search(r"\bmy\b", text) or (
            re.search(r"\bi (?:have|hold|'ve got|ve got)\b", text)
            and not re.search(r"\b(?:if|whether) i (?:have|hold|'ve got|ve got)\b", text)
        )

        if unsure:
            held = "yes" if has_one else "unknown"
        elif says_no:
            held = "no"
        elif has_one:
            held = "yes"
        else:
            held = "unknown"

        reading.clearance_held = Found(held, clause)
        reading.remarks.append(
            "A clearance is never marked as verified from the statement. Only a coordinator can verify it for a role."
        )
        return


# ---- interests -----------------------------------------------------------------

def _read_interests(clauses: list[str], concept_map: ConceptMap, reading: StatementReading) -> None:
    for clause in clauses:
        if not concept_map.find_concepts(clause):
            continue
        reading.interests.append(Found((_tidy_interest(clause), _importance(clause)), clause))


def _importance(clause: str) -> str:
    cue = importance_cue(clause)
    if cue in LOW_WORDS:
        return "low"
    if cue in MEDIUM_WORDS:
        return "medium"
    return "high"


def importance_cue(clause: str) -> Optional[str]:
    """The word that lowers an interest's importance, such as "ideally", if there is one."""
    text = clause.lower()
    for word in LOW_WORDS + MEDIUM_WORDS:
        if word in text:
            return word
    return None


def _tidy_interest(clause: str) -> str:
    """Drop the lead-in, so "I'd like to help people one to one" becomes "help people one to one"."""
    text = re.sub(r"^(?:and|so)\s+", "", clause.strip(), flags=re.IGNORECASE)
    text = re.sub(r"^(?:i'd|i would|would|i)\s+(?:really\s+)?(?:like|love|want|prefer|enjoy|hope)\s+(?:to\s+)?",
                  "", text, flags=re.IGNORECASE)
    text = re.sub(r"^(?:i'm\s+|i am\s+)?(?:happy|keen|glad)\s+to\s+", "", text, flags=re.IGNORECASE)
    for word in MEDIUM_WORDS + LOW_WORDS:
        text = re.sub(rf"\b{re.escape(word)}\b\s*", "", text, flags=re.IGNORECASE)
    return text.strip() or clause.strip()


# ---- helpers -------------------------------------------------------------------

def _split_at_negative(text: str) -> tuple[str, str]:
    found = re.search(NEGATIVE, text)
    if not found:
        return text, ""
    return text[: found.start()], text[found.start():]


def describe(name: str, value) -> str:
    if name == "days":
        return "free on " + ", ".join(value)
    if name == "times":
        return "free in the " + " and ".join(value)
    if name == "online_ok":
        return "can volunteer online" if value else "cannot volunteer online"
    if name == "in_person_ok":
        return "can volunteer in person" if value else "cannot volunteer in person"
    if name == "max_miles":
        return f"can travel up to {miles_text(value)}"
    if name == "clearance_held":
        return {
            "yes": "holds a safeguarding clearance, not yet verified for any role",
            "no": "does not hold a safeguarding clearance",
            "unknown": "not known whether they hold a safeguarding clearance",
        }[value]
    return str(value)
