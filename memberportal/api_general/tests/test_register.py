"""Pins the contract of POST /api/register/.

Registration is the only unauthenticated write path that creates a member, so
its serializer is the outermost boundary of the system: every field a new
member can set is declared there, and anything not declared is silently
dropped.

The endpoint needs no mocking beyond conftest's: `_send_register_emails`
queues every send through `transaction.on_commit`, which never fires under
pytest-django's non-transactional `django_db`, and `_subscribe_to_mailchimp`
returns early without an API key.
"""

import pytest
from constance.test import override_config
from django.contrib.auth import get_user_model
from django.urls import reverse

from api_general.models import EmailVerificationToken
from profile.models import Profile

User = get_user_model()

pytestmark = pytest.mark.django_db

EMAIL = "new.member@example.com"


@pytest.fixture(autouse=True)
def _throttle_rates(enable_throttling):
    # Register is a scoped-throttle view and can't run without its rate.
    pass


def _payload(**overrides):
    """A minimally valid registration body.

    mobile is included because REQUIRE_MOBILE is a module-level constant in
    api_general.views, not a Constance flag. screenName is included because
    REQUIRE_SCREEN_NAME defaults on.
    """
    body = {
        "email": EMAIL,
        "password": "correct-horse-battery",
        "firstName": "New",
        "lastName": "Member",
        "screenName": "newmember",
        "mobile": "0412345678",
    }
    body.update(overrides)
    return body


def _register(api_client, **overrides):
    return api_client.post(reverse("register"), _payload(**overrides), format="json")


def _profile():
    return User.objects.get(email=EMAIL).profile


def test_valid_registration_creates_user_and_profile(api_client):
    response = _register(api_client)

    assert response.status_code == 201
    profile = _profile()
    assert profile.first_name == "New"
    assert profile.last_name == "Member"
    assert profile.screen_name == "newmember"


def test_email_is_lowercased(api_client):
    response = _register(api_client, email="Mixed.Case@Example.COM")

    assert response.status_code == 201
    assert User.objects.filter(email="mixed.case@example.com").exists()


def test_password_is_hashed_and_usable(api_client):
    _register(api_client)

    user = User.objects.get(email=EMAIL)
    assert user.password != "correct-horse-battery"
    assert user.check_password("correct-horse-battery")


def test_new_account_starts_unverified_with_a_verification_token(api_client):
    _register(api_client)

    user = User.objects.get(email=EMAIL)
    assert user.email_verified is False
    assert EmailVerificationToken.objects.filter(user=user).exists()


def test_mobile_is_stored_in_e164(api_client):
    """A national-format number is read with PROFILE_DEFAULT_PHONE_REGION."""
    response = _register(api_client, mobile="0412345678")

    assert response.status_code == 201
    assert _profile().phone == "+61412345678"


@override_config(PROFILE_DEFAULT_PHONE_REGION="SE")
def test_mobile_uses_the_configured_default_region(api_client):
    response = _register(api_client, mobile="0701234567")

    assert response.status_code == 201
    assert _profile().phone == "+46701234567"


def test_missing_mobile_is_rejected(api_client):
    response = _register(api_client, mobile="")

    assert response.status_code == 400
    assert "error.fieldRequired" in str(response.data["mobile"])


def test_unparseable_mobile_is_rejected(api_client):
    response = _register(api_client, mobile="abcdef")

    assert response.status_code == 400
    assert "validation.invalidPhone" in str(response.data["mobile"])
    assert not User.objects.filter(email=EMAIL).exists()


@pytest.mark.parametrize("field", ["email", "password", "firstName", "lastName"])
def test_missing_required_field_is_rejected(api_client, field):
    body = _payload()
    del body[field]

    response = api_client.post(reverse("register"), body, format="json")

    assert response.status_code == 400
    assert field in response.data


@override_config(REQUIRE_SCREEN_NAME=True)
def test_screen_name_required_when_configured(api_client):
    response = _register(api_client, screenName="")

    assert response.status_code == 400
    assert "error.screenNameRequired" in str(response.data["screenName"])


@override_config(REQUIRE_SCREEN_NAME=False)
def test_screen_name_optional_when_not_configured(api_client):
    response = _register(api_client, screenName="")

    assert response.status_code == 201
    assert _profile().screen_name is None


@override_config(COLLECT_VEHICLE_REGISTRATION_PLATE=False)
def test_vehicle_plate_is_dropped_when_the_site_does_not_collect_it(api_client):
    response = _register(api_client, vehicleRegistrationPlate="ABC123")

    assert response.status_code == 201
    assert _profile().vehicle_registration_plate == ""


@override_config(COLLECT_VEHICLE_REGISTRATION_PLATE=True)
def test_vehicle_plate_is_stored_when_the_site_collects_it(api_client):
    response = _register(api_client, vehicleRegistrationPlate="ABC123")

    assert response.status_code == 201
    assert _profile().vehicle_registration_plate == "ABC123"


def test_undeclared_fields_are_ignored(api_client):
    """Only declared serializer fields reach the Profile."""
    response = _register(api_client, state="active", rfid="123456")

    assert response.status_code == 201
    profile = _profile()
    assert profile.state == "noob"
    assert profile.rfid is None


def test_duplicate_email_returns_409(api_client):
    _register(api_client)

    response = _register(api_client, screenName="different")

    assert response.status_code == 409
    assert response.data["message"] == "error.accountAlreadyExists"
    assert User.objects.filter(email=EMAIL).count() == 1


def test_duplicate_screen_name_returns_409(api_client):
    _register(api_client)

    response = _register(api_client, email="other@example.com")

    assert response.status_code == 409
    assert response.data["message"] == "error.screenNameAlreadyExists"
    assert Profile.objects.filter(screen_name="newmember").count() == 1


@override_config(ENABLE_REGISTRATION=False)
def test_registration_closed_returns_503(api_client):
    response = _register(api_client)

    assert response.status_code == 503
    assert response.data["message"] == "error.registrationClosed"
    assert not User.objects.filter(email=EMAIL).exists()
