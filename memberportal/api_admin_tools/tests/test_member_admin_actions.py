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


# --- the reason an admin gives for an action ---------------------------------
#
# Stored in the audit entry's `data` (as MarkInvoicePaid does with its
# comment) rather than appended to `description`, which is a 500-character
# column that PostgreSQL enforces.

REASON = "Card reported lost at the front desk."


def with_reason(profile, reason=REASON):
    """Descriptions of this member's log entries that carry the reason."""
    return list(
        UserEventLog.objects.filter(user=profile.user, data=reason).values_list(
            "description", flat=True
        )
    )


def admin_name(admin_member):
    return admin_member.get_full_name()


class TestReasonIsRecorded:
    def test_make_member(self, admin_client, admin_member):
        profile = ProfileFactory(inactive=True)

        admin_client.post(
            url(profile, "make-member"), {"reason": REASON}, format="json"
        )

        name = admin_name(admin_member)
        assert with_reason(profile) == [f"{name} activated member."]
        assert with_reason(admin_member) == [
            f"{name} activated member ({profile.get_full_name()})."
        ]

    @pytest.mark.parametrize(
        "paused_before, disabled, action",
        [(False, True, "paused"), (True, False, "resumed")],
    )
    def test_pausing_and_resuming_access(
        self, admin_client, admin_member, paused_before, disabled, action
    ):
        profile = ProfileFactory(active=True, admin_disabled_access=paused_before)

        admin_client.post(
            url(profile, "admin-disabled-access"),
            {"disabled": disabled, "reason": REASON},
            format="json",
        )

        assert with_reason(profile) == [f"Access {action} by admin."]
        assert with_reason(admin_member) == [
            f"{admin_name(admin_member)} {action} access for "
            f"{profile.get_full_name()}."
        ]

    @pytest.mark.parametrize(
        "locked_before, locked, action",
        [(False, True, "locked"), (True, False, "unlocked")],
    )
    def test_locking_and_unlocking(
        self, admin_client, admin_member, locked_before, locked, action
    ):
        profile = ProfileFactory(inactive=True, state_locked=locked_before)

        admin_client.post(
            url(profile, "state-lock"),
            {"locked": locked, "reason": REASON},
            format="json",
        )

        assert with_reason(profile) == [f"Account state {action} by admin."]
        assert with_reason(admin_member) == [
            f"{admin_name(admin_member)} {action} the account state for "
            f"{profile.get_full_name()}."
        ]

    @pytest.mark.parametrize(
        "state", ["active", "noob"], ids=["deactivated", "signup_lapsed"]
    )
    def test_cancelling_without_a_subscription(self, admin_client, admin_member, state):
        profile = ProfileFactory(state=state)

        admin_client.post(
            url(profile, "cancel-membership"), {"reason": REASON}, format="json"
        )

        how = "cancelled membership with no live subscription"
        assert with_reason(profile) == [f"Admin {how} (by {admin_name(admin_member)})."]
        assert with_reason(admin_member) == [
            f"{admin_name(admin_member)} {how} ({profile.get_full_name()})."
        ]

    @pytest.mark.parametrize(
        "kwargs",
        [{"active": True, "state_locked": True}, {"inactive": True}],
        ids=["refused_by_the_lock", "already_inactive"],
    )
    def test_a_cancel_that_changes_nothing_is_not_recorded_as_one(
        self, admin_client, admin_member, kwargs
    ):
        # complete_cancel refuses a locked active member and has nothing to
        # do for an inactive one; neither may be logged as a cancellation.
        profile = ProfileFactory(**kwargs)

        admin_client.post(
            url(profile, "cancel-membership"), {"reason": REASON}, format="json"
        )

        assert with_reason(profile) == []
        assert with_reason(admin_member) == []
        assert not any("cancelled membership" in d for d in descriptions(profile))

    def test_cancelling_at_period_end(self, admin_client, admin_member, stripe_cancel):
        profile = subscribed()

        admin_client.post(
            url(profile, "cancel-membership"),
            {"timing": "at_period_end", "reason": REASON},
            format="json",
        )

        how = "scheduled membership cancellation at period end"
        assert with_reason(profile) == [f"Admin {how} (by {admin_name(admin_member)})."]
        assert with_reason(admin_member) == [
            f"{admin_name(admin_member)} {how} ({profile.get_full_name()})."
        ]

    def test_cancelling_immediately(
        self,
        admin_client,
        admin_member,
        stripe_cancel,
        django_capture_on_commit_callbacks,
    ):
        profile = subscribed()

        with django_capture_on_commit_callbacks(execute=True):
            admin_client.post(
                url(profile, "cancel-membership"),
                {"timing": "immediately", "reason": REASON},
                format="json",
            )

        how = "cancelled membership immediately"
        assert with_reason(profile) == [f"Admin {how} (by {admin_name(admin_member)})."]
        # deactivate() adds its own "deactivated member" entry for the admin;
        # the reason belongs to the cancellation entry.
        assert with_reason(admin_member) == [
            f"{admin_name(admin_member)} {how} ({profile.get_full_name()})."
        ]

    def test_the_reason_is_trimmed(self, admin_client):
        profile = ProfileFactory(active=True)

        admin_client.post(
            url(profile, "admin-disabled-access"),
            {"disabled": True, "reason": f"  {REASON}\n"},
            format="json",
        )

        assert with_reason(profile) == ["Access paused by admin."]

    def test_a_long_reason_is_kept_whole_and_out_of_the_description(self, admin_client):
        reason = "x" * 2000
        profile = ProfileFactory(active=True)

        admin_client.post(
            url(profile, "admin-disabled-access"),
            {"disabled": True, "reason": reason},
            format="json",
        )

        assert with_reason(profile, reason) == ["Access paused by admin."]

    def test_without_a_reason_nothing_carries_one(self, admin_client):
        profile = ProfileFactory(active=True)

        admin_client.post(
            url(profile, "admin-disabled-access"), {"disabled": True}, format="json"
        )

        assert "Access paused by admin." in descriptions(profile)
        assert (
            not UserEventLog.objects.filter(logtype="admin").exclude(data="").exists()
        )

    def test_a_reason_that_is_not_text_is_ignored(self, admin_client):
        profile = ProfileFactory(active=True)

        response = admin_client.post(
            url(profile, "admin-disabled-access"),
            {"disabled": True, "reason": ["not", "text"]},
            format="json",
        )

        assert response.status_code == 200
        assert (
            not UserEventLog.objects.filter(logtype="admin").exclude(data="").exists()
        )

    @pytest.mark.parametrize("action", ["make-member", "cancel-membership"])
    def test_a_body_that_is_not_an_object_counts_as_no_reason(
        self, admin_client, action
    ):
        profile = ProfileFactory(inactive=True)

        response = admin_client.post(url(profile, action), [], format="json")

        assert response.status_code == 200

    def test_a_refused_action_records_no_reason(self, admin_client):
        profile = ProfileFactory(active=True)

        admin_client.post(
            url(profile, "state-lock"),
            {"locked": True, "reason": REASON},
            format="json",
        )

        assert with_reason(profile) == []


class TestMemberLogsShowTheReason:
    def test_each_event_carries_its_id_and_data(self, admin_client):
        profile = ProfileFactory()
        event = UserEventLog.objects.create(
            user=profile.user, description="Paused.", logtype="admin", data=REASON
        )

        response = admin_client.get(url(profile, "logs"))

        (row,) = response.data["userEventLogs"]
        assert row["id"] == event.id
        assert row["data"] == REASON

    def test_an_event_without_data_returns_an_empty_string(self, admin_client):
        profile = ProfileFactory()
        UserEventLog.objects.create(
            user=profile.user, description="Paused.", logtype="admin", data=None
        )

        response = admin_client.get(url(profile, "logs"))

        assert response.data["userEventLogs"][0]["data"] == ""


# --- REQUIRE_ADMIN_ACTION_REASON --------------------------------------------
#
# Off by default, so an action without a reason behaves exactly as upstream
# (every test above runs with it off). On, each action is refused before it
# touches anything unless the admin says why.

# (make the member, endpoint, body without a reason, "nothing changed" check)
ACTIONS = {
    "make_member": (
        lambda: ProfileFactory(inactive=True),
        "make-member",
        {},
        lambda profile: profile.state == "inactive",
    ),
    "pause_access": (
        lambda: ProfileFactory(active=True),
        "admin-disabled-access",
        {"disabled": True},
        lambda profile: profile.admin_disabled_access is False,
    ),
    "lock_state": (
        lambda: ProfileFactory(inactive=True),
        "state-lock",
        {"locked": True},
        lambda profile: profile.state_locked is False,
    ),
    "cancel_membership": (
        subscribed,
        "cancel-membership",
        {"timing": "immediately"},
        lambda profile: profile.stripe_subscription_id == SUBSCRIPTION_ID,
    ),
}

each_action = pytest.mark.parametrize(
    "make, action, body, unchanged", ACTIONS.values(), ids=ACTIONS.keys()
)


@pytest.mark.override_config(REQUIRE_ADMIN_ACTION_REASON=True)
class TestReasonRequired:
    @each_action
    @pytest.mark.parametrize("reason", [None, "", "   	", 42])
    def test_an_action_without_a_reason_is_refused(
        self, admin_client, stripe_cancel, make, action, body, unchanged, reason
    ):
        profile = make()
        if reason is not None:
            body = {**body, "reason": reason}

        response = admin_client.post(url(profile, action), body, format="json")

        assert response.status_code == 400
        assert response.data == {
            "success": False,
            "message": "adminTools.reasonRequired",
        }
        profile.refresh_from_db()
        assert unchanged(profile)
        assert stripe_cancel == []
        assert not UserEventLog.objects.filter(logtype="admin").exists()

    @each_action
    def test_an_action_with_a_reason_goes_ahead(
        self, admin_client, stripe_cancel, make, action, body, unchanged
    ):
        profile = make()

        response = admin_client.post(
            url(profile, action), {**body, "reason": REASON}, format="json"
        )

        assert response.status_code == 200
        profile.refresh_from_db()
        assert not unchanged(profile)
        assert with_reason(profile)

    @pytest.mark.parametrize("action", ["make-member", "cancel-membership"])
    def test_a_body_that_is_not_an_object_is_refused(self, admin_client, action):
        profile = ProfileFactory(active=True)

        response = admin_client.post(url(profile, action), [], format="json")

        assert response.status_code == 400
        assert response.data["message"] == "adminTools.reasonRequired"

    def test_a_malformed_body_is_still_rejected_first(self, admin_client):
        # The existing validation keeps its bare 400 ahead of the reason check.
        profile = ProfileFactory(active=True)

        response = admin_client.post(
            url(profile, "admin-disabled-access"), {"disabled": "yes"}, format="json"
        )

        assert response.status_code == 400
        assert response.data is None


class TestConfigAdvertisesTheFlag:
    def test_off_by_default(self, api_client):
        response = api_client.get("/api/config/")

        assert response.data["features"]["requireAdminActionReason"] is False

    @pytest.mark.override_config(REQUIRE_ADMIN_ACTION_REASON=True)
    def test_on(self, api_client):
        response = api_client.get("/api/config/")

        assert response.data["features"]["requireAdminActionReason"] is True
