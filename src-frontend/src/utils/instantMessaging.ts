// A member's handle on the space's instant messaging platform, named by
// INSTANT_MESSAGING_PLATFORM (config's `features.profile.instantMessagingPlatform`).

// A translatable label: an i18n key and the parameters it interpolates.
export interface HandleLabel {
  key: string;
  params?: Record<string, string>;
}

/**
 * Whether the handle is shown, on the member's own profile form and on the
 * admin member page.
 *
 * Shown when the site names a platform, or when the member has a handle from
 * before the platform was blanked, so it can still be corrected or removed.
 */
export function showDiscordHandle(
  platform: string | null | undefined,
  handle: string | null | undefined
): boolean {
  return !!platform?.trim() || !!handle;
}

// "<platform> Handle", or a generic label when no platform is named.
export function discordHandleLabel(
  platform: string | null | undefined
): HandleLabel {
  const name = platform?.trim();
  return name
    ? { key: 'form.discordHandle', params: { platform: name } }
    : { key: 'form.discordHandleNoPlatform' };
}
