"""A member's instant messaging handle (Profile.discord_handle) on every path
that reads or writes it: the frontend config, the member's own profile, and
the admin member editor.

The cleaning rules themselves (trimming, blank is NULL, length, text only)
are in profile/tests/test_instant_messaging.py; this file pins that each
endpoint applies them. INSTANT_MESSAGING_PLATFORM decides whether members
are offered the field: blank (the default) hides it and the member's own
edit ignores it, except that a member who already has a handle can still
correct or remove it. When set, it's optional, and it isn't locked by
MEMBER_CAN_EDIT_BASIC_DETAILS: a chat handle is the member's own choice,
like their screen name. The admin editor takes it either way.
"""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework_api_key.models import APIKey

from tests.factories import ProfileFactory

pytestmark = pytest.mark.django_db

OFFERED = pytest.mark.override_config(INSTANT_MESSAGING_PLATFORM="Discord")


def _handle(profile):
    profile.refresh_from_db()
    return profile.discord_handle


def _client(member):
    client = APIClient()
    client.force_authenticate(user=member.user)
    return client


# --- The frontend config ---------------------------------------------------


def _profile_features(api_client):
    return api_client.get("/api/config/").data["features"]["profile"]


def test_config_advertises_no_platform_by_default(api_client):
    assert _profile_features(api_client)["instantMessagingPlatform"] == ""


@pytest.mark.override_config(INSTANT_MESSAGING_PLATFORM=" Slack ")
def test_config_advertises_the_platform_trimmed(api_client):
    assert _profile_features(api_client)["instantMessagingPlatform"] == "Slack"


# --- The member's own profile ---------------------------------------------


def _self_edit(member, **overrides):
    body = {
        "email": member.user.email,
        "firstName": member.first_name,
        "lastName": member.last_name,
        "phone": member.phone,
        "screenName": member.screen_name,
        "vehicleRegistrationPlate": "",
        **overrides,
    }
    return _client(member).put(reverse("api_profile"), body, format="json")


class TestSelfRead:
    def test_a_member_without_one_gets_null(self, member):
        data = _client(member).get(reverse("api_profile")).data

        assert data["discordHandle"] is None

    def test_get_returns_the_handle_even_when_not_offered(self):
        """An admin may have entered one, or it was taken before the
        platform was blanked."""
        member = ProfileFactory(discord_handle="maker#1234")

        data = _client(member).get(reverse("api_profile")).data

        assert data["discordHandle"] == "maker#1234"


class TestSelfEditWhenNotOffered:
    def test_the_handle_is_ignored_for_a_member_without_one(self, member):
        response = _self_edit(member, screenName="renamed", discordHandle="maker")

        assert response.status_code == 200
        member.refresh_from_db()
        assert member.screen_name == "renamed"
        assert member.discord_handle is None

    def test_a_member_with_one_can_still_correct_it(self):
        member = ProfileFactory(discord_handle="maker#1234")

        response = _self_edit(member, discordHandle="maker")

        assert response.status_code == 200
        assert _handle(member) == "maker"

    def test_a_member_with_one_can_still_clear_it(self):
        member = ProfileFactory(discord_handle="maker#1234")

        response = _self_edit(member, discordHandle="")

        assert response.status_code == 200
        assert _handle(member) is None


@OFFERED
class TestSelfEditWhenOffered:
    def test_the_handle_is_saved_trimmed(self, member):
        response = _self_edit(member, discordHandle="  maker  ")

        assert response.status_code == 200
        assert _handle(member) == "maker"

    @pytest.mark.parametrize("blank", ["", None])
    def test_it_is_optional_and_can_be_cleared(self, blank):
        member = ProfileFactory(discord_handle="maker")

        response = _self_edit(member, discordHandle=blank)

        assert response.status_code == 200
        assert _handle(member) is None

    def test_a_request_without_it_leaves_it_alone(self):
        """An older client that doesn't know about it can't wipe it."""
        member = ProfileFactory(discord_handle="maker")

        response = _self_edit(member, screenName="renamed")

        assert response.status_code == 200
        assert _handle(member) == "maker"

    def test_an_overlong_handle_is_rejected_and_nothing_is_saved(self, member):
        response = _self_edit(member, screenName="renamed", discordHandle="x" * 101)

        assert response.status_code == 400
        assert response.data["message"] == "error.discordHandleTooLong"
        member.refresh_from_db()
        assert member.screen_name != "renamed"
        assert member.discord_handle is None

    def test_a_handle_that_isnt_text_is_rejected(self, member):
        response = _self_edit(member, discordHandle=["maker"])

        assert response.status_code == 400
        assert response.data["message"] == "error.discordHandleInvalid"

    @pytest.mark.override_config(
        INSTANT_MESSAGING_PLATFORM="Discord", MEMBER_CAN_EDIT_BASIC_DETAILS=False
    )
    def test_it_stays_editable_when_basic_details_are_locked(self, member):
        """Unlike the phone and emergency contact, it isn't contact data an
        admin needs to vouch for; it's the member's own, like a screen name."""
        response = _self_edit(member, discordHandle="maker")

        assert response.status_code == 200
        assert _handle(member) == "maker"


# --- The admin member editor ----------------------------------------------


def _admin_edit(admin_client, member, **overrides):
    body = {
        "email": member.user.email,
        "rfidCard": "",
        "firstName": member.first_name,
        "lastName": member.last_name,
        "phone": member.phone,
        "screenName": member.screen_name,
        "vehicleRegistrationPlate": "",
        "excludeFromEmailExport": False,
        **overrides,
    }
    return admin_client.put(
        reverse("MemberProfile", kwargs={"member_id": member.user.id}),
        body,
        format="json",
    )


def _listed(client, member):
    return next(
        m for m in client.get(reverse("GetMembers")).data if m["id"] == member.user.id
    )


class TestAdmin:
    def test_the_member_list_includes_the_handle(self, admin_client):
        member = ProfileFactory(discord_handle="maker#1234")

        assert _listed(admin_client, member)["discordHandle"] == "maker#1234"

    def test_an_api_key_client_gets_the_handle_too(self, api_client):
        """Unlike the emergency contact it's the member's own, chosen to be
        found by: a chat bot linking members is a likely reader."""
        member = ProfileFactory(discord_handle="maker#1234")
        _, key = APIKey.objects.create_key(name="integration")
        api_client.credentials(HTTP_AUTHORIZATION=f"Api-Key {key}")

        assert _listed(api_client, member)["discordHandle"] == "maker#1234"

    def test_the_handle_is_saved_trimmed_even_when_not_offered(
        self, admin_client, member
    ):
        response = _admin_edit(admin_client, member, discordHandle=" maker ")

        assert response.status_code == 200
        assert _handle(member) == "maker"

    def test_a_blank_handle_clears_it(self, admin_client):
        member = ProfileFactory(discord_handle="maker")

        response = _admin_edit(admin_client, member, discordHandle="")

        assert response.status_code == 200
        assert _handle(member) is None

    def test_a_request_without_it_leaves_it_alone(self, admin_client):
        member = ProfileFactory(discord_handle="maker")

        response = _admin_edit(admin_client, member, screenName="renamed")

        assert response.status_code == 200
        assert _handle(member) == "maker"

    def test_an_overlong_handle_is_rejected_and_nothing_is_saved(
        self, admin_client, member
    ):
        response = _admin_edit(
            admin_client, member, screenName="renamed", discordHandle="x" * 101
        )

        assert response.status_code == 400
        assert response.data["message"] == "error.discordHandleTooLong"
        member.refresh_from_db()
        assert member.screen_name != "renamed"
        assert member.discord_handle is None
