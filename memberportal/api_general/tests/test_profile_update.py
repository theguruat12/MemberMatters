"""Pins PUT /api/profile/ -- a member editing their own profile."""

import pytest
from constance.test import override_config
from django.urls import reverse

from tests.factories import ProfileFactory

pytestmark = pytest.mark.django_db


def _body(member, **overrides):
    """What ProfileForm.vue sends: the whole form, unchanged fields included."""
    body = {
        "email": member.user.email,
        "firstName": member.first_name,
        "lastName": member.last_name,
        "phone": member.phone,
        "screenName": member.screen_name,
        "vehicleRegistrationPlate": "",
    }
    body.update(overrides)
    return body


def _put(client, member, **overrides):
    return client.put(reverse("api_profile"), _body(member, **overrides), format="json")


def test_get_returns_the_members_own_details(authed_client, member):
    response = authed_client.get(reverse("api_profile"))

    assert response.status_code == 200
    assert response.data["email"] == member.user.email
    assert response.data["phone"] == member.phone
    assert response.data["screenName"] == member.screen_name


def test_update_saves_the_editable_fields(authed_client, member):
    response = _put(
        authed_client,
        member,
        firstName="Renamed",
        screenName="renamed",
        vehicleRegistrationPlate="ABC123",
    )

    assert response.status_code == 200
    member.refresh_from_db()
    assert member.first_name == "Renamed"
    assert member.screen_name == "renamed"
    assert member.vehicle_registration_plate == "ABC123"


def test_phone_is_normalised_to_e164(authed_client, member):
    response = _put(authed_client, member, phone="  (04) 1234 5678 ")

    assert response.status_code == 200
    member.refresh_from_db()
    assert member.phone == "+61412345678"


def test_unparseable_phone_is_rejected(authed_client, member):
    before = member.phone

    response = _put(authed_client, member, phone="abcdef", firstName="Changed")

    assert response.status_code == 400
    assert response.data["message"] == "validation.invalidPhone"
    member.refresh_from_db()
    assert member.phone == before
    assert member.first_name != "Changed"


def test_screen_name_taken_by_another_member_returns_409(authed_client, member):
    other = ProfileFactory()

    response = _put(authed_client, member, screenName=other.screen_name.upper())

    assert response.status_code == 409
    assert response.data["message"] == "error.screenNameAlreadyExists"


@override_config(MEMBER_CAN_EDIT_BASIC_DETAILS=False)
def test_basic_details_are_left_alone_when_locked(authed_client, member):
    before = (member.first_name, member.phone)

    response = _put(
        authed_client, member, firstName="Changed", phone="abcdef", screenName="new"
    )

    assert response.status_code == 200
    member.refresh_from_db()
    assert (member.first_name, member.phone) == before
    assert member.screen_name == "new"
