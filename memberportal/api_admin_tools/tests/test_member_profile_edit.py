"""Pins the admin member editor: GET /api/admin/members/ and
PUT /api/admin/members/<id>/profile/."""

import pytest
from django.urls import reverse
from rest_framework_api_key.models import APIKey

from tests.factories import ProfileFactory

pytestmark = pytest.mark.django_db


def _body(member, **overrides):
    """What MemberProfileTab.vue sends: the whole form plus the export flag."""
    body = {
        "email": member.user.email,
        "rfidCard": member.rfid or "",
        "firstName": member.first_name,
        "lastName": member.last_name,
        "phone": member.phone,
        "screenName": member.screen_name,
        "vehicleRegistrationPlate": "",
        "excludeFromEmailExport": False,
    }
    body.update(overrides)
    return body


def _put(client, member, **overrides):
    return client.put(
        reverse("MemberProfile", kwargs={"member_id": member.user.id}),
        _body(member, **overrides),
        format="json",
    )


def _listed(client, member):
    response = client.get(reverse("GetMembers"))
    assert response.status_code == 200
    return next(m for m in response.data if m["id"] == member.user.id)


def test_member_list_includes_the_profile_details(admin_client, member):
    listed = _listed(admin_client, member)

    assert listed["email"] == member.user.email
    assert listed["phone"] == member.phone
    assert listed["screenName"] == member.screen_name


def test_member_list_is_admin_only(authed_client):
    assert authed_client.get(reverse("GetMembers")).status_code == 403


def test_member_list_accepts_an_api_key(api_client, member):
    """Integrations (door bots and the like) read the list with an API key
    rather than a staff login."""
    _, key = APIKey.objects.create_key(name="integration")
    api_client.credentials(HTTP_AUTHORIZATION=f"Api-Key {key}")

    listed = _listed(api_client, member)

    assert listed["email"] == member.user.email


def test_update_saves_the_profile(admin_client, member):
    response = _put(
        admin_client,
        member,
        firstName="Renamed",
        screenName="renamed",
        vehicleRegistrationPlate="ABC123",
        excludeFromEmailExport=True,
    )

    assert response.status_code == 200
    member.refresh_from_db()
    assert member.first_name == "Renamed"
    assert member.screen_name == "renamed"
    assert member.vehicle_registration_plate == "ABC123"
    assert member.exclude_from_email_export is True


def test_phone_is_normalised_to_e164(admin_client, member):
    response = _put(admin_client, member, phone="  (04) 1234 5678 ")

    assert response.status_code == 200
    member.refresh_from_db()
    assert member.phone == "+61412345678"


def test_unparseable_phone_is_rejected(admin_client, member):
    before = member.phone

    response = _put(admin_client, member, phone="abcdef", firstName="Changed")

    assert response.status_code == 400
    assert response.data["message"] == "validation.invalidPhone"
    member.refresh_from_db()
    assert member.phone == before
    assert member.first_name != "Changed"


def test_screen_name_taken_by_another_member_returns_409(admin_client, member):
    other = ProfileFactory()

    response = _put(admin_client, member, screenName=other.screen_name)

    assert response.status_code == 409
    assert response.data["message"] == "error.screenNameAlreadyExists"


def test_update_is_admin_only(authed_client, member):
    assert _put(authed_client, member).status_code == 403
