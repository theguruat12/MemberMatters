"""Emergency contact details on every path that reads or writes them:
signup, the member's own profile, and the admin member editor.

The cleaning rules themselves (trimming, E.164, lengths, required) are in
profile/tests/test_emergency_contact.py; this file pins that each endpoint
applies them. COLLECT_EMERGENCY_CONTACT_INFO decides whether signup and the
member's own edit take the fields, and makes the name and phone mandatory
when they do; a member who already has one can still correct or remove it
after the site stops collecting. The admin editor takes them either way and
never requires them, and only staff, not API-key clients, can read them in
the member list.
"""

import pytest
from constance.test import override_config
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework_api_key.models import APIKey

from tests.factories import ProfileFactory

User = get_user_model()

pytestmark = pytest.mark.django_db

EMAIL = "new.member@example.com"

CONTACT = {
    "emergencyContactName": "Jane Doe",
    "emergencyContactPhone": "(04) 9876 5432",
    "emergencyContactRelationship": "Sister",
}

STORED = {
    "emergency_contact_name": "Jane Doe",
    "emergency_contact_phone": "+61498765432",
    "emergency_contact_relationship": "Sister",
}

EMPTY = dict.fromkeys(STORED)

COLLECTING = pytest.mark.override_config(COLLECT_EMERGENCY_CONTACT_INFO=True)

# A key left out of the request, as opposed to sent blank.
ABSENT = object()


def _stored(profile):
    profile.refresh_from_db()
    return {field: getattr(profile, field) for field in STORED}


def _with_contact(**overrides):
    return ProfileFactory(**{**STORED, **overrides})


def _client(member):
    client = APIClient()
    client.force_authenticate(user=member.user)
    return client


# --- Signup ------------------------------------------------------------------


@pytest.fixture
def _throttle_rates(enable_throttling):
    pass


def _register(api_client, **overrides):
    body = {
        "email": EMAIL,
        "password": "correct-horse-battery",
        "firstName": "New",
        "lastName": "Member",
        "screenName": "newmember",
        "mobile": "0412345678",
        **overrides,
    }
    return api_client.post(reverse("register"), body, format="json")


@pytest.mark.usefixtures("_throttle_rates")
class TestSignupWhenNotCollecting:
    def test_the_fields_are_ignored(self, api_client):
        response = _register(api_client, **CONTACT)

        assert response.status_code == 201
        assert _stored(User.objects.get(email=EMAIL).profile) == EMPTY

    def test_an_invalid_phone_is_ignored_too(self, api_client):
        response = _register(api_client, emergencyContactPhone="abc")

        assert response.status_code == 201
        assert _stored(User.objects.get(email=EMAIL).profile) == EMPTY


@COLLECTING
@pytest.mark.usefixtures("_throttle_rates")
class TestSignupWhenCollecting:
    def test_the_contact_is_stored_with_the_phone_in_e164(self, api_client):
        response = _register(api_client, **CONTACT)

        assert response.status_code == 201
        assert _stored(User.objects.get(email=EMAIL).profile) == STORED

    @pytest.mark.parametrize("field", ["emergencyContactName", "emergencyContactPhone"])
    @pytest.mark.parametrize("missing", [ABSENT, "", "   ", None])
    def test_a_missing_name_or_phone_is_rejected(self, api_client, field, missing):
        body = dict(CONTACT)
        if missing is ABSENT:
            del body[field]
        else:
            body[field] = missing

        response = _register(api_client, **body)

        assert response.status_code == 400
        assert response.data[field] == [f"error.{field}Required"]
        assert not User.objects.filter(email=EMAIL).exists()

    @pytest.mark.parametrize("blank", ["", None])
    def test_the_relationship_is_optional(self, api_client, blank):
        response = _register(
            api_client, **CONTACT | {"emergencyContactRelationship": blank}
        )

        assert response.status_code == 201
        stored = _stored(User.objects.get(email=EMAIL).profile)
        assert stored == STORED | {"emergency_contact_relationship": None}

    def test_an_invalid_phone_is_rejected(self, api_client):
        response = _register(api_client, **CONTACT | {"emergencyContactPhone": "abc"})

        assert response.status_code == 400
        assert response.data["emergencyContactPhone"] == [
            "validation.invalidEmergencyContactPhone"
        ]
        assert not User.objects.filter(email=EMAIL).exists()

    def test_an_overlong_name_is_rejected(self, api_client):
        response = _register(
            api_client, **CONTACT | {"emergencyContactName": "x" * 101}
        )

        assert response.status_code == 400
        assert response.data["emergencyContactName"] == [
            "error.emergencyContactNameTooLong"
        ]


def test_config_advertises_whether_the_contact_is_collected(api_client):
    signup = api_client.get("/api/config/").data["features"]["signup"]
    assert signup["collectEmergencyContactInfo"] is False

    with override_config(COLLECT_EMERGENCY_CONTACT_INFO=True):
        signup = api_client.get("/api/config/").data["features"]["signup"]
    assert signup["collectEmergencyContactInfo"] is True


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


class TestSelfEditWhenNotCollecting:
    def test_get_still_returns_the_contact(self):
        """Admins may have entered one, or it was collected before the
        flag was turned off."""
        member = _with_contact()

        data = _client(member).get(reverse("api_profile")).data

        assert data["emergencyContactName"] == "Jane Doe"
        assert data["emergencyContactPhone"] == "+61498765432"
        assert data["emergencyContactRelationship"] == "Sister"

    def test_the_fields_are_ignored_for_a_member_without_one(self, member):
        response = _self_edit(member, screenName="renamed", **CONTACT)

        assert response.status_code == 200
        member.refresh_from_db()
        assert member.screen_name == "renamed"
        assert _stored(member) == EMPTY

    def test_a_member_with_one_can_still_clear_it(self):
        """Collected before the flag was turned off, it's still theirs to
        remove, and no longer required."""
        member = _with_contact()

        response = _self_edit(member, **dict.fromkeys(CONTACT, ""))

        assert response.status_code == 200
        assert _stored(member) == EMPTY

    def test_a_member_with_one_can_still_correct_it(self):
        member = _with_contact()

        response = _self_edit(
            member, **CONTACT | {"emergencyContactPhone": "0412 000 111"}
        )

        assert response.status_code == 200
        assert _stored(member) == STORED | {"emergency_contact_phone": "+61412000111"}


@COLLECTING
class TestSelfEditWhenCollecting:
    def test_the_contact_is_saved_with_the_phone_in_e164(self, member):
        response = _self_edit(member, **CONTACT)

        assert response.status_code == 200
        assert _stored(member) == STORED

    @pytest.mark.parametrize("field", ["emergencyContactName", "emergencyContactPhone"])
    def test_the_name_and_phone_cannot_be_cleared(self, field):
        member = _with_contact()

        response = _self_edit(member, **CONTACT | {field: ""})

        assert response.status_code == 400
        assert response.data["message"] == f"error.{field}Required"
        assert _stored(member) == STORED

    def test_the_relationship_can_be_cleared(self):
        member = _with_contact()

        response = _self_edit(member, **CONTACT | {"emergencyContactRelationship": ""})

        assert response.status_code == 200
        assert _stored(member) == STORED | {"emergency_contact_relationship": None}

    def test_a_request_without_the_fields_leaves_them_alone(self):
        """An older client that doesn't know about them can't wipe them, or
        be refused for not sending them."""
        member = _with_contact()

        response = _self_edit(member, screenName="renamed")

        assert response.status_code == 200
        assert _stored(member) == STORED

    def test_a_partial_request_leaves_the_other_fields_alone(self):
        member = _with_contact()

        response = _self_edit(member, emergencyContactRelationship="Friend")

        assert response.status_code == 200
        assert _stored(member) == STORED | {"emergency_contact_relationship": "Friend"}

    def test_an_invalid_phone_is_rejected_and_nothing_is_saved(self, member):
        response = _self_edit(
            member, screenName="renamed", **CONTACT | {"emergencyContactPhone": "abc"}
        )

        assert response.status_code == 400
        assert response.data["message"] == "validation.invalidEmergencyContactPhone"
        member.refresh_from_db()
        assert member.screen_name != "renamed"
        assert _stored(member) == EMPTY

    def test_an_overlong_relationship_is_rejected(self, member):
        response = _self_edit(
            member, **CONTACT | {"emergencyContactRelationship": "x" * 51}
        )

        assert response.status_code == 400
        assert response.data["message"] == "error.emergencyContactRelationshipTooLong"

    # These set both flags: the closest override_config marker wins, so a
    # method-level one replaces the class's rather than adding to it.

    @pytest.mark.override_config(
        COLLECT_EMERGENCY_CONTACT_INFO=True, MEMBER_CAN_EDIT_BASIC_DETAILS=False
    )
    def test_it_is_left_alone_when_basic_details_are_locked(self):
        """It's personal contact data, like the member's own phone and email,
        so it's locked with them."""
        member = _with_contact()

        response = _self_edit(
            member,
            screenName="renamed",
            **CONTACT | {"emergencyContactPhone": "abc", "emergencyContactName": ""},
        )

        assert response.status_code == 200
        member.refresh_from_db()
        assert member.screen_name == "renamed"
        assert _stored(member) == STORED

    @pytest.mark.override_config(
        COLLECT_EMERGENCY_CONTACT_INFO=True, MEMBER_CAN_EDIT_BASIC_DETAILS=False
    )
    def test_a_missing_contact_doesnt_block_other_edits_when_locked(self, member):
        """The member can't fill it in, so it can't be demanded of them."""
        response = _self_edit(
            member, screenName="renamed", **dict.fromkeys(CONTACT, "")
        )

        assert response.status_code == 200
        member.refresh_from_db()
        assert member.screen_name == "renamed"
        assert _stored(member) == EMPTY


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


class TestAdminEdit:
    def test_the_member_list_includes_the_contact(self, admin_client):
        member = _with_contact()

        listed = next(
            m
            for m in admin_client.get(reverse("GetMembers")).data
            if m["id"] == member.user.id
        )

        assert listed["emergencyContactName"] == "Jane Doe"
        assert listed["emergencyContactPhone"] == "+61498765432"
        assert listed["emergencyContactRelationship"] == "Sister"

    def test_an_api_key_client_doesnt_get_the_contact(self, api_client):
        """It's a third party's details; integrations reading the member list
        with an API key have no need for them."""
        member = _with_contact()
        _, key = APIKey.objects.create_key(name="integration")
        api_client.credentials(HTTP_AUTHORIZATION=f"Api-Key {key}")

        listed = next(
            m
            for m in api_client.get(reverse("GetMembers")).data
            if m["id"] == member.user.id
        )

        assert listed["email"] == member.user.email
        assert not set(CONTACT) & set(listed)

    def test_signup_progress_doesnt_include_the_contact(self, admin_client):
        member = _with_contact()

        listed = next(
            m
            for m in admin_client.get(reverse("SignupProgress")).data
            if m["id"] == member.user.id
        )

        assert not set(CONTACT) & set(listed)

    def test_the_contact_is_saved_with_the_phone_in_e164(self, admin_client, member):
        response = _admin_edit(admin_client, member, **CONTACT)

        assert response.status_code == 200
        assert _stored(member) == STORED

    def test_blank_values_clear_the_contact(self, admin_client):
        member = _with_contact()

        response = _admin_edit(admin_client, member, **dict.fromkeys(CONTACT, None))

        assert response.status_code == 200
        assert _stored(member) == EMPTY

    def test_a_request_without_the_fields_leaves_them_alone(self, admin_client):
        member = _with_contact()

        response = _admin_edit(admin_client, member, screenName="renamed")

        assert response.status_code == 200
        assert _stored(member) == STORED

    def test_a_partial_request_leaves_the_other_fields_alone(self, admin_client):
        member = _with_contact()

        response = _admin_edit(admin_client, member, emergencyContactName="Janet")

        assert response.status_code == 200
        assert _stored(member) == STORED | {"emergency_contact_name": "Janet"}

    def test_a_value_that_isnt_text_is_rejected(self, admin_client, member):
        response = _admin_edit(admin_client, member, emergencyContactName={"a": 1})

        assert response.status_code == 400
        assert response.data["message"] == "error.emergencyContactInvalid"
        assert _stored(member) == EMPTY

    def test_an_invalid_phone_is_rejected_and_nothing_is_saved(
        self, admin_client, member
    ):
        response = _admin_edit(
            admin_client,
            member,
            screenName="renamed",
            **CONTACT | {"emergencyContactPhone": "abc"},
        )

        assert response.status_code == 400
        assert response.data["message"] == "validation.invalidEmergencyContactPhone"
        member.refresh_from_db()
        assert member.screen_name != "renamed"
        assert _stored(member) == EMPTY

    @COLLECTING
    def test_an_admin_can_save_a_member_without_one_when_collecting(
        self, admin_client, member
    ):
        """Members who joined before the flag was on have none; an admin
        fixing something else on their record mustn't be blocked by that."""
        response = _admin_edit(
            admin_client, member, screenName="renamed", **dict.fromkeys(CONTACT, "")
        )

        assert response.status_code == 200
        member.refresh_from_db()
        assert member.screen_name == "renamed"
        assert _stored(member) == EMPTY
