"""Hard checks. These decide whether a role is possible at all, before any ranking."""

from __future__ import annotations

from .models import DAY_NAMES, FAIL, PASS, UNKNOWN, Check, Opportunity, Volunteer

FROM_RECORD = "opportunity record"
FROM_VOLUNTEER = "volunteer's own account"
FROM_COORDINATOR = "coordinator's restricted records"


def run_all_checks(opportunity: Opportunity, volunteer: Volunteer, verified: frozenset = frozenset()) -> list[Check]:
    # verified = (credential, role id) pairs from coordinator records, passed in
    # separately because it never comes from the volunteer.
    checks = [
        check_availability(opportunity, volunteer),
        check_location(opportunity, volunteer),
    ]
    checks.extend(check_requirements(opportunity, volunteer, verified))
    return checks


def check_availability(opportunity: Opportunity, volunteer: Volunteer) -> Check:
    if not opportunity.day or not opportunity.time:
        return unknown(
            "availability",
            "The record does not say when this role takes place.",
            to_confirm="Confirm the day and time of the role.",
        )

    when = f"{DAY_NAMES.get(opportunity.day, opportunity.day)} {opportunity.time}"
    if opportunity.day in volunteer.days and opportunity.time in volunteer.times:
        return passed("availability", f"{when}, which fits when you are free.")
    return failed("availability", f"{when}, which is outside the times you gave.")


def check_location(opportunity: Opportunity, volunteer: Volunteer) -> Check:
    if opportunity.mode == "online":
        return _check_online(volunteer)
    if opportunity.mode == "in_person":
        return _check_in_person(opportunity, volunteer)

    return unknown(
        "location",
        "The record does not say if this is online or in person.",
        to_confirm="Confirm whether the role is online or in person.",
    )


def _check_online(volunteer: Volunteer) -> Check:
    if volunteer.online_ok:
        return passed("location", "Online, so there is no travel.")
    return failed("location", "Online only, and you need an in-person role.")


def _check_in_person(opportunity: Opportunity, volunteer: Volunteer) -> Check:
    if not volunteer.in_person_ok:
        return failed("location", "In person, and you can only volunteer online.")

    limit = volunteer.max_travel_miles
    distance = opportunity.distance_miles

    if limit is None:
        return unknown(
            "location",
            "In person, and we do not know how far you can travel.",
            to_confirm="Ask the volunteer how far they can travel.",
            source=FROM_VOLUNTEER,
        )

    if distance is None:
        return unknown(
            "location",
            "In person, but the record does not say how far away it is.",
            to_confirm=(
                f"Distance is not on the record. Confirm the venue is within "
                f"{miles(limit)} of the volunteer before referring."
            ),
        )

    if distance <= limit:
        return passed("location", f"{miles(distance)} away, within your {limit:g} mile limit.")
    return failed("location", f"{miles(distance)} away, beyond your {limit:g} mile limit.")


def check_requirements(opportunity: Opportunity, volunteer: Volunteer, verified: frozenset = frozenset()) -> list[Check]:
    # "None listed" means the record is silent, so we don't invent extra checks
    if not opportunity.requirements:
        return [passed("requirements", "No extra requirement is listed on the record.")]

    return [_check_requirement(req, opportunity, volunteer, verified) for req in opportunity.requirements]


def _check_requirement(requirement: str, opportunity: Opportunity, volunteer: Volunteer, verified) -> Check:
    label = requirement.replace("_", " ")
    name = f"requirement: {label}"
    held = volunteer.credentials.get(requirement)

    # Holding a clearance isn't enough, it has to be verified for this role
    if (requirement, opportunity.id) in verified:
        return passed(name, f"Needs a verified {label}, and yours has been verified for this role.",
                      source=FROM_COORDINATOR)

    if held == "no":
        # treated as a fail here, although an organisation might arrange a new check
        return failed(name, f"Needs a verified {label}, and you do not have one at the moment.",
                      source=FROM_VOLUNTEER)

    if held == "yes":
        return unknown(
            name,
            f"Needs a verified {label}. You have one, but it has not been checked for this role yet.",
            to_confirm=f"Check the volunteer's existing {label} is valid for this role before referring.",
            source=FROM_VOLUNTEER,
        )

    return unknown(
        name,
        f"Needs a verified {label}, and we do not know whether you have one.",
        to_confirm=f"Ask whether the volunteer holds a {label}, then verify it for this role.",
        source=FROM_VOLUNTEER,
    )


def passed(name: str, detail: str, source: str = FROM_RECORD) -> Check:
    return Check(name, PASS, detail, source)


def failed(name: str, detail: str, source: str = FROM_RECORD) -> Check:
    return Check(name, FAIL, detail, source)


def unknown(name: str, detail: str, to_confirm: str, source: str = FROM_RECORD) -> Check:
    return Check(name, UNKNOWN, detail, source, to_confirm)


def miles(value: float) -> str:
    return "1 mile" if value == 1 else f"{value:g} miles"
