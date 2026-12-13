export const EMERGENCY_CONTACT_FIELDS = [
  'emergencyContactName',
  'emergencyContactPhone',
  'emergencyContactRelationship',
] as const;

export type EmergencyContactField = (typeof EMERGENCY_CONTACT_FIELDS)[number];

export type EmergencyContact = Partial<
  Record<EmergencyContactField, string | null>
>;

/**
 * Whether a member's emergency contact is shown, on the admin member page and
 * on the member's own profile form.
 *
 * Shown when the site collects it (COLLECT_EMERGENCY_CONTACT_INFO), or when
 * the member has one from before the site stopped, so it can still be
 * corrected or removed.
 */
export function showEmergencyContact(
  collecting: boolean,
  member: EmergencyContact
): boolean {
  return (
    collecting || EMERGENCY_CONTACT_FIELDS.some((field) => !!member[field])
  );
}
