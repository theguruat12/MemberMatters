import { describe, expect, it } from 'vitest';
import { showEmergencyContact } from './emergencyContact';

describe('showEmergencyContact', () => {
  it('shows it whenever the site collects it', () => {
    expect(showEmergencyContact(true, {})).toBe(true);
  });

  it('hides it when not collecting and the member has none', () => {
    expect(
      showEmergencyContact(false, {
        emergencyContactName: null,
        emergencyContactPhone: '',
        emergencyContactRelationship: null,
      })
    ).toBe(false);
  });

  it.each([
    'emergencyContactName',
    'emergencyContactPhone',
    'emergencyContactRelationship',
  ] as const)(
    'shows a %s kept from before the site stopped collecting',
    (field) => {
      expect(showEmergencyContact(false, { [field]: 'x' })).toBe(true);
    }
  );
});
