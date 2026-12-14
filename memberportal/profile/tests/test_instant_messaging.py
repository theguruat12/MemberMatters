"""The cleaning rules for a member's instant messaging handle, shared by the
member's own profile edit and the admin member editor."""

import pytest

from profile.instant_messaging import (
    InstantMessagingHandleError,
    clean_discord_handle,
    instant_messaging_platform,
)


def test_a_missing_key_leaves_the_handle_alone():
    """A client that doesn't send it can't wipe it."""
    assert clean_discord_handle({"screenName": "x"}) == {}


def test_the_handle_is_trimmed():
    assert clean_discord_handle({"discordHandle": "  maker#1234 "}) == {
        "discord_handle": "maker#1234"
    }


@pytest.mark.parametrize("blank", ["", "   ", None])
def test_a_blank_handle_is_stored_as_null(blank):
    assert clean_discord_handle({"discordHandle": blank}) == {"discord_handle": None}


def test_a_handle_at_the_column_width_is_kept():
    assert clean_discord_handle({"discordHandle": "x" * 100}) == {
        "discord_handle": "x" * 100
    }


def test_an_overlong_handle_is_rejected():
    with pytest.raises(InstantMessagingHandleError) as error:
        clean_discord_handle({"discordHandle": "x" * 101})

    assert error.value.message == "error.discordHandleTooLong"


@pytest.mark.parametrize("value", [123, ["maker"], {"name": "maker"}, True])
def test_anything_but_text_is_rejected(value):
    with pytest.raises(InstantMessagingHandleError) as error:
        clean_discord_handle({"discordHandle": value})

    assert error.value.message == "error.discordHandleInvalid"


@pytest.mark.django_db
def test_the_platform_is_blank_by_default():
    assert instant_messaging_platform() == ""


@pytest.mark.django_db
@pytest.mark.override_config(INSTANT_MESSAGING_PLATFORM="  Discord ")
def test_the_platform_is_trimmed():
    assert instant_messaging_platform() == "Discord"


@pytest.mark.django_db
@pytest.mark.override_config(INSTANT_MESSAGING_PLATFORM="   ")
def test_a_whitespace_platform_counts_as_blank():
    assert instant_messaging_platform() == ""
