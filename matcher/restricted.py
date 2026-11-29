"""Coordinator verifications. Restricted data, so kept out of the volunteer's own record.

match() joins these to a volunteer by id while checking requirements, without
copying anything into the volunteer.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import InputError, read_json_object


@dataclass(frozen=True)
class Verification:
    volunteer_id: str
    credential: str  # e.g. "safeguarding_clearance"
    role_id: str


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
    if not volunteer_id:
        return set()
    return {(v.credential, v.role_id) for v in verifications if v.volunteer_id == volunteer_id}
