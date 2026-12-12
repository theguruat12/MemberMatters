"""The admin member actions: Make Member, pause/resume access, cancel
membership and the state lock, plus the member log that records them.

Exercised through the HTTP endpoints the admin member page calls. The
profile-side state machines have their own suites under profile/tests; these
pin what each endpoint accepts, refuses and leaves in the member's log.
"""

from types import SimpleNamespace

import pytest

from profile.models import UserEventLog
from tests.factories import PaymentPlanFactory, ProfileFactory

pytestmark = pytest.mark.django_db

SUBSCRIPTION_ID = "sub_admin_actions"


def url(profile, action):
    return f"/api/admin/members/{profile.user.id}/{action}/"


def descriptions(profile):
    return list(
        UserEventLog.objects.filter(user=profile.user).values_list(
            "description", flat=True
        )
    )


def raise_runtime_error(*args, **kwargs):
    raise RuntimeError("notification provider down")


@pytest.fixture
def stripe_cancel(monkeypatch):
    """Stub the Stripe calls MemberCancelMembership makes. Records the names."""
    calls = []

    def record(name, result=None):
        def _call(*args, **kwargs):
            calls.append(name)
            return result if result is not None else {}

        return _call

    monkeypatch.setattr(
        "stripe.Subscription.modify",
        lambda subscription_id, cancel_at_period_end: (
            calls.append("Subscription.modify")
            or SimpleNamespace(cancel_at_period_end=cancel_at_period_end)
        ),
    )
    monkeypatch.setattr("stripe.Subscription.retrieve", record("Subscription.retrieve"))
    monkeypatch.setattr("stripe.Subscription.delete", record("Subscription.delete"))
    monkeypatch.setattr(
        "stripe.Invoice.list",
        record("Invoice.list", SimpleNamespace(auto_paging_iter=lambda: iter([]))),
    )
    return calls


def subscribed(**kwargs):
    return ProfileFactory(
        active=True,
        subscription_active=True,
        stripe_subscription_id=SUBSCRIPTION_ID,
        membership_plan=PaymentPlanFactory(),
        **kwargs,
    )


class TestMakeMember:
    def test_activates_a_settled_non_member(self, admin_client, admin_member):
        profile = ProfileFactory(inactive=True)

        response = admin_client.post(url(profile, "make-member"))

        assert response.status_code == 200
        assert response.data == {"success": True, "outcome": "activated"}
        profile.refresh_from_db()
        assert profile.state == "active"
        assert any("activated member" in d for d in descriptions(profile))
        assert any("activated member" in d for d in descriptions(admin_member))

    def test_a_locked_member_is_refused(self, admin_client):
        profile = ProfileFactory(inactive=True, state_locked=True)

        response = admin_client.post(url(profile, "make-member"))

        assert response.status_code == 409
        assert response.data["message"] == "adminTools.activateLockedNotAllowed"
        profile.refresh_from_db()
        assert profile.state == "inactive"

    def test_a_non_admin_is_forbidden(self, authed_client):
        profile = ProfileFactory(inactive=True)

        response = authed_client.post(url(profile, "make-member"))

        assert response.status_code == 403

    def test_failing_notifications_do_not_break_the_request(
        self, admin_client, monkeypatch
    ):
        # Re-activating an inactive member sends an SMS and an email. Both
        # are isolated in Profile.activate(), so a Twilio or Postmark outage
        # must not turn the admin's click into a 500.
        from profile.models import User
        from services import sms as sms_module

        monkeypatch.setattr(
            sms_module.SMS, "send_activated_access", raise_runtime_error
        )
        monkeypatch.setattr(User, "email_enable_member_access", raise_runtime_error)
        profile = ProfileFactory(inactive=True)

        response = admin_client.post(url(profile, "make-member"))

        assert response.status_code == 200
        profile.refresh_from_db()
        assert profile.state == "active"


class TestAdminDisabledAccess:
    def test_pausing_sets_the_flag(self, admin_client, admin_member):
        profile = ProfileFactory(active=True)

        response = admin_client.post(
            url(profile, "admin-disabled-access"), {"disabled": True}, format="json"
        )

        assert response.status_code == 200
        profile.refresh_from_db()
        assert profile.admin_disabled_access is True
        assert "Access paused by admin." in descriptions(profile)
        assert any("paused access for" in d for d in descriptions(admin_member))

    def test_resuming_clears_the_flag(self, admin_client):
        profile = ProfileFactory(active=True, admin_disabled_access=True)

        response = admin_client.post(
            url(profile, "admin-disabled-access"), {"disabled": False}, format="json"
        )

        assert response.status_code == 200
        profile.refresh_from_db()
        assert profile.admin_disabled_access is False
        assert "Access resumed by admin." in descriptions(profile)

    def test_a_non_boolean_is_rejected(self, admin_client):
        profile = ProfileFactory(active=True)

        response = admin_client.post(
            url(profile, "admin-disabled-access"), {"disabled": "yes"}, format="json"
        )

        assert response.status_code == 400
        profile.refresh_from_db()
        assert profile.admin_disabled_access is False

    def test_pausing_access_leaves_billing_alone(self, admin_client, stripe_cancel):
        # Access and billing are separate levers: the pause must never touch
        # the subscription.
        profile = subscribed()

        admin_client.post(
            url(profile, "admin-disabled-access"), {"disabled": True}, format="json"
        )

        profile.refresh_from_db()
        assert profile.subscription_status == "active"
        assert profile.stripe_subscription_id == SUBSCRIPTION_ID
        assert stripe_cancel == []


class TestStateLock:
    def test_locking_a_non_member(self, admin_client, admin_member):
        profile = ProfileFactory(inactive=True)

        response = admin_client.post(
            url(profile, "state-lock"), {"locked": True}, format="json"
        )

        assert response.status_code == 200
        profile.refresh_from_db()
        assert profile.state_locked is True
        assert "Account state locked by admin." in descriptions(profile)
        assert any("locked the account state" in d for d in descriptions(admin_member))

    def test_locking_an_active_member_is_refused(self, admin_client):
        profile = ProfileFactory(active=True)

        response = admin_client.post(
            url(profile, "state-lock"), {"locked": True}, format="json"
        )

        assert response.status_code == 409
        assert response.data["message"] == "adminTools.lockNotAllowed"

    def test_a_non_boolean_is_rejected(self, admin_client):
        profile = ProfileFactory(inactive=True)

        response = admin_client.post(
            url(profile, "state-lock"), {"locked": "yes"}, format="json"
        )

        assert response.status_code == 400


class TestCancelMembership:
    def test_without_a_subscription_the_member_is_deactivated(
        self, admin_client, admin_member
    ):
        profile = ProfileFactory(active=True)

        response = admin_client.post(url(profile, "cancel-membership"))

        assert response.status_code == 200
        profile.refresh_from_db()
        assert profile.state == "inactive"
        assert any("deactivated member" in d for d in descriptions(admin_member))

    def test_at_period_end_schedules_the_cancellation(
        self, admin_client, stripe_cancel
    ):
        profile = subscribed()

        response = admin_client.post(
            url(profile, "cancel-membership"),
            {"timing": "at_period_end"},
            format="json",
        )

        assert response.status_code == 200
        profile.refresh_from_db()
        assert profile.subscription_status == "cancelling"
        assert profile.state == "active"
        assert stripe_cancel == ["Subscription.modify"]
        assert any(
            "scheduled membership cancellation" in d for d in descriptions(profile)
        )

    def test_immediately_ends_the_subscription(
        self, admin_client, stripe_cancel, django_capture_on_commit_callbacks
    ):
        profile = subscribed()

        with django_capture_on_commit_callbacks(execute=True):
            response = admin_client.post(
                url(profile, "cancel-membership"),
                {"timing": "immediately"},
                format="json",
            )

        assert response.status_code == 200
        profile.refresh_from_db()
        assert profile.stripe_subscription_id is None
        assert profile.subscription_status == "inactive"
        assert profile.state == "inactive"
        assert "Subscription.delete" in stripe_cancel

    def test_an_unknown_timing_is_rejected(self, admin_client, stripe_cancel):
        profile = subscribed()

        response = admin_client.post(
            url(profile, "cancel-membership"), {"timing": "someday"}, format="json"
        )

        assert response.status_code == 400
        assert response.data["message"] == "billing.invalidTiming"
        assert stripe_cancel == []

    def test_cancelling_leaves_an_access_pause_alone(self, admin_client, stripe_cancel):
        profile = subscribed(admin_disabled_access=True)

        admin_client.post(
            url(profile, "cancel-membership"),
            {"timing": "at_period_end"},
            format="json",
        )

        profile.refresh_from_db()
        assert profile.admin_disabled_access is True


class TestMemberLogs:
    def test_returns_each_event_with_its_type_and_date(self, admin_client):
        profile = ProfileFactory()
        profile.user.log_event("Something happened.", "admin")

        response = admin_client.get(url(profile, "logs"))

        assert response.status_code == 200
        (event,) = response.data["userEventLogs"]
        assert event["description"] == "Something happened."
        assert event["logtype"] == "Admin Action"
        assert event["date"] is not None
