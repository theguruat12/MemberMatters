"""clean_emergency_contact(): the one place the three profile writers --
signup, the member's own profile edit and the admin member editor -- turn
request data into the emergency contact columns."""

import pytest
from constance.test import override_config

from profile.emergency_contact import (
    EmergencyContactError,
    clean_emergency_contact,
)

# The phone's default region is read from Constance, which is DB-backed.
pytestmark = pytest.mark.django_db

FULL = {
    "emergencyContactName": "Jane Doe",
    "emergencyContactPhone": "0498765432",
    "emergencyContactRelationship": "Sister",
}


def _error(data, required=False):
    with pytest.raises(EmergencyContactError) as excinfo:
        clean_emergency_contact(data, required=required)
    return excinfo.value


def test_maps_request_keys_to_profile_columns():
    assert clean_emergency_contact(FULL) == {
        "emergency_contact_name": "Jane Doe",
        "emergency_contact_phone": "+61498765432",
        "emergency_contact_relationship": "Sister",
    }


def test_surrounding_whitespace_is_trimmed():
    cleaned = clean_emergency_contact(
        {
            "emergencyContactName": "  Jane Doe ",
            "emergencyContactPhone": "  (04) 9876 5432  ",
            "emergencyContactRelationship": " Sister ",
        }
    )

    assert cleaned == {
        "emergency_contact_name": "Jane Doe",
        "emergency_contact_phone": "+61498765432",
        "emergency_contact_relationship": "Sister",
    }


@pytest.mark.parametrize("blank", [None, "", "   "])
def test_blank_values_become_none_when_not_required(blank):
    cleaned = clean_emergency_contact(
        {
            "emergencyContactName": blank,
            "emergencyContactPhone": blank,
            "emergencyContactRelationship": blank,
        }
    )

    assert cleaned == {
        "emergency_contact_name": None,
        "emergency_contact_phone": None,
        "emergency_contact_relationship": None,
    }


def test_absent_keys_are_left_out():
    """Only what the request sends is returned, so a caller saving the
    result leaves the other columns alone."""
    assert clean_emergency_contact({}) == {}
    assert clean_emergency_contact({"emergencyContactName": "Jane"}) == {
        "emergency_contact_name": "Jane"
    }


@override_config(PROFILE_DEFAULT_PHONE_REGION="SE")
def test_phone_uses_the_configured_default_region():
    cleaned = clean_emergency_contact({"emergencyContactPhone": "070-123 45 67"})

    assert cleaned["emergency_contact_phone"] == "+46701234567"


def test_an_international_phone_keeps_its_country_code():
    cleaned = clean_emergency_contact({"emergencyContactPhone": "+46701234567"})

    assert cleaned["emergency_contact_phone"] == "+46701234567"


def test_an_unparseable_phone_is_rejected():
    error = _error({"emergencyContactPhone": "abcdef"})

    assert error.field == "emergencyContactPhone"
    assert error.message == "validation.invalidEmergencyContactPhone"


@pytest.mark.parametrize(
    "field,limit",
    [
        ("emergencyContactName", 100),
        ("emergencyContactPhone", 20),
        ("emergencyContactRelationship", 50),
    ],
)
def test_an_overlong_value_is_rejected(field, limit):
    error = _error({field: "1" * (limit + 1)})

    assert error.field == field
    assert error.message == f"error.{field}TooLong"


@pytest.mark.parametrize(
    "field,limit",
    [("emergencyContactName", 100), ("emergencyContactRelationship", 50)],
)
def test_a_value_at_the_column_width_is_accepted(field, limit):
    cleaned = clean_emergency_contact({field: "x" * limit})

    assert len(next(v for v in cleaned.values() if v)) == limit


@pytest.mark.parametrize("value", [42, True, {"a": 1}, ["Jane"]])
def test_a_value_that_isnt_text_is_rejected(value):
    """The edit endpoints read raw JSON, so anything can arrive here; it's
    refused rather than stored as Python's text for it."""
    error = _error({"emergencyContactName": value})

    assert error.field == "emergencyContactName"
    assert error.message == "error.emergencyContactInvalid"


@pytest.mark.parametrize("field", ["emergencyContactName", "emergencyContactPhone"])
def test_name_and_phone_are_required_when_asked(field):
    error = _error({**FULL, field: ""}, required=True)

    assert error.field == field
    assert error.message == f"error.{field}Required"


def test_relationship_stays_optional_when_required():
    cleaned = clean_emergency_contact(
        {**FULL, "emergencyContactRelationship": ""}, required=True
    )

    assert cleaned["emergency_contact_relationship"] is None


def test_an_absent_name_or_phone_isnt_an_error_when_required():
    """Absent means "leave it as it is"; only a blank value clears it."""
    cleaned = clean_emergency_contact(
        {"emergencyContactRelationship": "Sister"}, required=True
    )

    assert cleaned == {"emergency_contact_relationship": "Sister"}
