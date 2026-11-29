"""Checking input before it is matched.

match() calls these before doing anything else, so every way of running the
matcher (web form, terminal, a JSON file, or code) gets the same checks. All
problems are collected and reported together, so the person can fix them in
one go instead of one at a time.
"""

from __future__ import annotations

from numbers import Number

from .models import DAY_NAMES, Opportunity, Volunteer

TIMES = ["daytime", "evening"]
MODES = ["online", "in_person"]
HELD_VALUES = ["yes", "no", "unknown"]


def problems_with_volunteer(volunteer: Volunteer) -> list[str]:
    problems = []
    problems += _availability_problems(volunteer)
    problems += _travel_problems(volunteer)
    problems += _credential_problems(volunteer)
    problems += _preference_problems(volunteer)
    return problems


def problems_with_verifications(verifications, opportunities: list[Opportunity]) -> list[str]:
    """Coordinator records must point at a real role that actually asks for that credential."""
    problems = []
    roles = {opportunity.id: opportunity for opportunity in opportunities}

    for verification in verifications:
        label = verification.credential.replace("_", " ")
        role = roles.get(verification.role_id)
        if role is None:
            problems.append(f"A coordinator record verifies a {label} for '{verification.role_id}', "
                            f"which is not a known role.")
        elif verification.credential not in role.requirements:
            problems.append(f"A coordinator record verifies a {label} for {role.title}, "
                            f"but that role does not ask for one.")
    return problems


def problems_with_opportunities(opportunities: list[Opportunity]) -> list[str]:
    problems = []
    seen_ids = set()

    for opportunity in opportunities:
        name = opportunity.title or opportunity.id or "An opportunity"

        if not opportunity.id or not opportunity.title:
            problems.append(f"{name} needs both an id and a title.")
        if opportunity.id in seen_ids:
            problems.append(f"The id '{opportunity.id}' is used by more than one opportunity.")
        seen_ids.add(opportunity.id)

        # Missing values are allowed, because records can be incomplete. Values
        # that are present must make sense.
        if opportunity.day is not None and opportunity.day not in DAY_NAMES:
            problems.append(f"{name} has an unknown day '{opportunity.day}'.")
        if opportunity.time is not None and opportunity.time not in TIMES:
            problems.append(f"{name} has an unknown time '{opportunity.time}'.")
        if opportunity.mode is not None and opportunity.mode not in MODES:
            problems.append(f"{name} has an unknown mode '{opportunity.mode}'.")

        distance = opportunity.distance_miles
        if distance is not None and (not _is_number(distance) or distance < 0):
            problems.append(f"{name} has a distance that is not a positive number: {distance!r}.")
        if opportunity.mode == "online" and distance is not None:
            problems.append(f"{name} is online but also has a distance. One of these is wrong.")

    return problems


def _availability_problems(volunteer: Volunteer) -> list[str]:
    problems = []

    if not volunteer.days:
        problems.append("Choose at least one day the volunteer is free.")
    for day in volunteer.days:
        if day not in DAY_NAMES:
            problems.append(f"'{day}' is not a day of the week. Use Mon, Tue, Wed, Thu, Fri, Sat or Sun.")

    if not volunteer.times:
        problems.append("Choose at least one time the volunteer is free.")
    for time in volunteer.times:
        if time not in TIMES:
            problems.append(f"'{time}' is not a known time. Use {' or '.join(TIMES)}.")

    return problems


def _travel_problems(volunteer: Volunteer) -> list[str]:
    problems = []

    if not volunteer.online_ok and not volunteer.in_person_ok:
        problems.append("The volunteer must be able to volunteer online, in person, or both.")

    miles = volunteer.max_travel_miles
    if miles is not None and (not _is_number(miles) or miles < 0):
        problems.append(f"Furthest travel must be a number of miles, 0 or more, or left empty. Got {miles!r}.")

    return problems


def _credential_problems(volunteer: Volunteer) -> list[str]:
    problems = []
    for name, held in volunteer.credentials.items():
        if held not in HELD_VALUES:
            label = name.replace("_", " ")
            problems.append(f"Whether the volunteer holds a {label} must be yes, no or unknown. Got {held!r}.")
    return problems


def _preference_problems(volunteer: Volunteer) -> list[str]:
    problems = []
    for preference in volunteer.preferences:
        if not str(preference.text).strip():
            problems.append("An interest is empty. Remove it or write what the volunteer would like to do.")
        if not _is_number(preference.weight) or preference.weight <= 0:
            problems.append(f"The importance of '{preference.text}' must be a positive number.")
    return problems


def _is_number(value) -> bool:
    # bool is a kind of number in Python, but True miles makes no sense.
    return isinstance(value, Number) and not isinstance(value, bool)
