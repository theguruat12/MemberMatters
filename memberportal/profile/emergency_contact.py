"""Emergency contact details, shared by signup, profile self-edit and the
admin member editor so all three store the same thing."""

from constance import config

from profile.phone import to_e164

# (request key, Profile column, column width)
FIELDS = (
    ("emergencyContactName", "emergency_contact_name", 100),
    ("emergencyContactPhone", "emergency_contact_phone", 20),
    ("emergencyContactRelationship", "emergency_contact_relationship", 50),
)

# What `required` makes mandatory. The relationship is extra context; a name
# and a number are what someone needs in an emergency.
REQUIRED_KEYS = ("emergencyContactName", "emergencyContactPhone")


class EmergencyContactError(ValueError):
    """A rejected value: `field` is the request key, `message` an i18n key."""

    def __init__(self, field, message):
        super().__init__(message)
        self.field = field
        self.message = message


def clean_emergency_contact(data, required=False):
    """Return ``{Profile column: value}`` for the emergency contact keys in
    ``data``.

    Only keys present in ``data`` are returned, so a caller that saves the
    result leaves the other columns alone: a client that doesn't send a
    field can't wipe it. Values are trimmed, a blank one becomes ``None``,
    and anything that isn't text is rejected. The phone is normalised to
    E.164 using PROFILE_DEFAULT_PHONE_REGION, like the member's own. With
    ``required``, a blank name or phone is rejected.

    Raises ``EmergencyContactError`` for the first value that's rejected.
    """
    cleaned = {}
    for key, column, max_length in FIELDS:
        if key not in data:
            continue

        raw = data[key]
        if raw is not None and not isinstance(raw, str):
            raise EmergencyContactError(key, "error.emergencyContactInvalid")
        value = (raw or "").strip()

        if not value:
            if required and key in REQUIRED_KEYS:
                raise EmergencyContactError(key, f"error.{key}Required")
            cleaned[column] = None
            continue

        if len(value) > max_length:
            raise EmergencyContactError(key, f"error.{key}TooLong")

        if key == "emergencyContactPhone":
            try:
                value = to_e164(value, config.PROFILE_DEFAULT_PHONE_REGION)
            except ValueError:
                raise EmergencyContactError(
                    key, "validation.invalidEmergencyContactPhone"
                )

        cleaned[column] = value
    return cleaned
