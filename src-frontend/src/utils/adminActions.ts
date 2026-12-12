// Logic behind the admin member action dialogs (Make Member, pause/resume
// access, cancel membership, state lock) and the member event log.

// Subscription statuses where the member is paying for the current period.
// "cancelling" still counts: they've paid up to the end of it.
const ACTIVE_BILLING_STATUSES = ['active', 'cancelling'];

export function hasActiveBilling(subscriptionStatus?: string | null): boolean {
  return ACTIVE_BILLING_STATUSES.includes(subscriptionStatus ?? '');
}

export type AccessGrant = 'makeMember' | 'resumeAccess';

/**
 * Whether a dialog that grants access should warn that the member has no
 * active billing. It warns but never blocks: comping a member is allowed.
 *
 * Only meaningful when the space bills memberships through the portal.
 * Resuming a paused member gives door access back only if they're active;
 * Make Member always grants it.
 */
export function warnsOfNoBilling(
  grant: AccessGrant,
  member: { state?: string | null; subscriptionStatus?: string | null },
  membershipPaymentsEnabled: boolean
): boolean {
  if (!membershipPaymentsEnabled) return false;
  if (hasActiveBilling(member.subscriptionStatus)) return false;
  return grant === 'makeMember' || member.state === 'active';
}

/** True when the reason is required and only whitespace (or empty). */
export function reasonIsMissing(reason: string, required: boolean): boolean {
  return required && reason.trim() === '';
}

/**
 * The extra detail to show under an event log row: the reason an admin gave,
 * a mark-paid comment, a Stripe error and so on. Empty when there's none, or
 * when the description already ends with it: SMS log rows read
 * "Sent SMS by X: <body>" and store the same body as their data. Only that
 * exact shape is skipped, so a short reason that merely appears in its
 * description ("member", "access") still shows.
 */
export function logRowDetail(row: {
  description?: string | null;
  data?: string | null;
}): string {
  const data = (row.data ?? '').trim();
  if (!data) return '';
  if ((row.description ?? '').trimEnd().endsWith(`: ${data}`)) return '';
  return data;
}
