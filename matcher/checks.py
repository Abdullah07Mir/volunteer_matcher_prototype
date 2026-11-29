"""Hard checks: can this volunteer do this role at all?

These run before any ranking, so a role that fails one is left out however
well it matches the volunteer's interests. When a fact is missing, the check
returns UNKNOWN and says what a coordinator would need to find out. It never
guesses in either direction.
"""

from __future__ import annotations

from .models import DAY_NAMES, FAIL, PASS, UNKNOWN, Check, Opportunity, Volunteer

FROM_RECORD = "opportunity record"
FROM_VOLUNTEER = "volunteer's own account"
FROM_COORDINATOR = "coordinator's restricted records"


def run_all_checks(opportunity: Opportunity, volunteer: Volunteer, verified: frozenset = frozenset()) -> list[Check]:
    """verified holds the coordinator's checks for this volunteer, as (credential, role id) pairs.

    It is passed in separately, never read from the volunteer, because it comes
    from restricted records rather than from what the volunteer says.
    """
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
    free_then = opportunity.day in volunteer.days and opportunity.time in volunteer.times

    if free_then:
        return passed("availability", f"{when}, which fits when you are free.")
    return failed("availability", f"{when}, which is outside the times you gave.")


def check_location(opportunity: Opportunity, volunteer: Volunteer) -> Check:
    if opportunity.mode == "online":
        return _check_online_role(volunteer)
    if opportunity.mode == "in_person":
        return _check_in_person_role(opportunity, volunteer)

    return unknown(
        "location",
        "The record does not say if this is online or in person.",
        to_confirm="Confirm whether the role is online or in person.",
    )


def _check_online_role(volunteer: Volunteer) -> Check:
    if volunteer.online_ok:
        return passed("location", "Online, so there is no travel.")
    return failed("location", "Online only, and you need an in-person role.")


def _check_in_person_role(opportunity: Opportunity, volunteer: Volunteer) -> Check:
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
    # "None listed" only tells us the record is silent. We take the record as it
    # stands rather than inventing checks, and the assumptions say so.
    if not opportunity.requirements:
        return [passed("requirements", "No extra requirement is listed on the record.")]

    return [_check_one_requirement(requirement, opportunity, volunteer, verified)
            for requirement in opportunity.requirements]


def _check_one_requirement(requirement: str, opportunity: Opportunity, volunteer: Volunteer, verified) -> Check:
    """A requirement is only met when it has been verified for this particular role.

    Holding a clearance is not the same as holding one that is valid here. The
    volunteer in the cases has a clearance but does not know if it covers a new
    role, which is exactly the gap this check is meant to show.
    """
    label = requirement.replace("_", " ")
    name = f"requirement: {label}"
    held = volunteer.credentials.get(requirement)  # what the volunteer says, not checked

    if (requirement, opportunity.id) in verified:
        return passed(name, f"Needs a verified {label}, and yours has been verified for this role.",
                      source=FROM_COORDINATOR)

    if held == "no":
        # Counted as a fail for this shortlist. In practice the organisation may be
        # able to arrange a new check, which a coordinator could still offer.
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


# Small helpers, so that each check above reads like a sentence.

def passed(name: str, detail: str, source: str = FROM_RECORD) -> Check:
    return Check(name, PASS, detail, source)


def failed(name: str, detail: str, source: str = FROM_RECORD) -> Check:
    return Check(name, FAIL, detail, source)


def unknown(name: str, detail: str, to_confirm: str, source: str = FROM_RECORD) -> Check:
    return Check(name, UNKNOWN, detail, source, to_confirm)


def miles(value: float) -> str:
    return "1 mile" if value == 1 else f"{value:g} miles"
