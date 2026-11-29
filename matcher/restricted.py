"""Coordinator-only records, kept apart from what volunteers say about themselves.

A volunteer can say "I have a safeguarding clearance". Only a coordinator can
record that it has been checked and is valid for a particular role. Those
records are restricted organisational data, so they live in their own file
and are never written into the volunteer's details.

match() joins them to a volunteer only while it checks that volunteer's
requirements, using the volunteer's id. The volunteer's own record is not
changed, and nothing restricted is copied into it.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import InputError, read_json_object


@dataclass(frozen=True)
class Verification:
    volunteer_id: str
    credential: str  # e.g. "safeguarding_clearance"
    role_id: str     # the opportunity it has been checked for


def load_verifications(path) -> list[Verification]:
    data = read_json_object(path, "a list of verifications")
    verifications = []
    for number, record in enumerate(data.get("verifications", []), start=1):
        try:
            verifications.append(Verification(**record))
        except TypeError as error:
            raise InputError([f"Verification {number} in {path} has a missing or unknown field: {error}"])
    return verifications


def verified_for(volunteer_id: str, verifications: list[Verification]) -> set[tuple[str, str]]:
    """The (credential, role id) pairs a coordinator has verified for this volunteer."""
    if not volunteer_id:
        return set()
    return {(v.credential, v.role_id) for v in verifications if v.volunteer_id == volunteer_id}
