"""A member's handle on the space's instant messaging platform, shared by the
member's own profile edit and the admin member editor so both store the same
thing. The column is Profile.discord_handle; INSTANT_MESSAGING_PLATFORM names
the platform, and offers the field to members when set."""

from constance import config

KEY = "discordHandle"
COLUMN = "discord_handle"
MAX_LENGTH = 100


class InstantMessagingHandleError(ValueError):
    """A rejected handle: `message` is an i18n key."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


def instant_messaging_platform():
    """INSTANT_MESSAGING_PLATFORM, trimmed. Blank means members aren't
    offered the field."""
    return config.INSTANT_MESSAGING_PLATFORM.strip()


def clean_discord_handle(data):
    """Return ``{Profile column: value}`` for the handle in ``data``, or
    ``{}`` when it isn't there, so a client that doesn't send it can't wipe
    it.

    The value is trimmed and a blank one becomes ``None``.

    Raises ``InstantMessagingHandleError`` for anything that isn't text, or
    is longer than the column.
    """
    if KEY not in data:
        return {}

    raw = data[KEY]
    if raw is not None and not isinstance(raw, str):
        raise InstantMessagingHandleError("error.discordHandleInvalid")
    value = (raw or "").strip()

    if len(value) > MAX_LENGTH:
        raise InstantMessagingHandleError("error.discordHandleTooLong")

    return {COLUMN: value or None}
