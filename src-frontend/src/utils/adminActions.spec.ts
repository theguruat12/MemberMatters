import { describe, it, expect } from 'vitest';
import {
  hasActiveBilling,
  logRowDetail,
  reasonIsMissing,
  warnsOfNoBilling,
} from './adminActions';

describe('hasActiveBilling', () => {
  it.each(['active', 'cancelling'])('counts %s as paying', (status) => {
    expect(hasActiveBilling(status)).toBe(true);
  });

  it.each(['inactive', 'pending', '', null, undefined])(
    'does not count %s',
    (status) => {
      expect(hasActiveBilling(status)).toBe(false);
    }
  );
});

describe('warnsOfNoBilling', () => {
  const unpaid = { state: 'inactive', subscriptionStatus: 'inactive' };

  it('warns when making an unpaid member a member', () => {
    expect(warnsOfNoBilling('makeMember', unpaid, true)).toBe(true);
  });

  it('warns about a pending invoice, which is not paid yet', () => {
    expect(
      warnsOfNoBilling(
        'makeMember',
        { state: 'noob', subscriptionStatus: 'pending' },
        true
      )
    ).toBe(true);
  });

  it('does not warn when the member is paying', () => {
    expect(
      warnsOfNoBilling(
        'makeMember',
        { state: 'inactive', subscriptionStatus: 'cancelling' },
        true
      )
    ).toBe(false);
  });

  it('does not warn when the space does not bill memberships', () => {
    expect(warnsOfNoBilling('makeMember', unpaid, false)).toBe(false);
  });

  it('warns when resuming an active, unpaid member', () => {
    expect(
      warnsOfNoBilling(
        'resumeAccess',
        { state: 'active', subscriptionStatus: 'inactive' },
        true
      )
    ).toBe(true);
  });

  it('does not warn when resuming a member who is not active', () => {
    // Lifting the pause gives no door access back until they're active.
    expect(warnsOfNoBilling('resumeAccess', unpaid, true)).toBe(false);
  });
});

describe('reasonIsMissing', () => {
  it.each(['', '   ', '\n\t'])('flags %j when required', (reason) => {
    expect(reasonIsMissing(reason, true)).toBe(true);
  });

  it('accepts any text when required', () => {
    expect(reasonIsMissing(' lost card ', true)).toBe(false);
  });

  it('never flags an optional reason', () => {
    expect(reasonIsMissing('', false)).toBe(false);
  });
});

describe('logRowDetail', () => {
  it('shows the reason an admin gave', () => {
    expect(
      logRowDetail({
        description: 'Access paused by admin.',
        data: 'Lost card',
      })
    ).toBe('Lost card');
  });

  it('trims the detail', () => {
    expect(logRowDetail({ description: 'x', data: '  Lost card\n' })).toBe(
      'Lost card'
    );
  });

  it.each(['', '   ', null, undefined])('is empty for %j', (data) => {
    expect(logRowDetail({ description: 'x', data })).toBe('');
  });

  it('skips an SMS body the description already ends with', () => {
    expect(
      logRowDetail({
        description: 'Sent SMS by Admin: Your access has been enabled.\n\n',
        data: 'Your access has been enabled.\n\n',
      })
    ).toBe('');
  });

  it('shows a reason that happens to appear in the description', () => {
    expect(
      logRowDetail({ description: 'Jane activated member.', data: 'member' })
    ).toBe('member');
    expect(
      logRowDetail({ description: 'Access paused by admin.', data: 'access' })
    ).toBe('access');
  });

  it('copes with a missing description', () => {
    expect(logRowDetail({ data: 'Lost card' })).toBe('Lost card');
  });
});
