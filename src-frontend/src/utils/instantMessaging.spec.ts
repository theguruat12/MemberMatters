import { describe, expect, it } from 'vitest';
import { discordHandleLabel, showDiscordHandle } from './instantMessaging';

describe('showDiscordHandle', () => {
  it('shows it whenever the site names a platform', () => {
    expect(showDiscordHandle('Discord', null)).toBe(true);
  });

  it.each(['', '   ', null, undefined])(
    'hides it when the platform is %j and the member has none',
    (platform) => {
      expect(showDiscordHandle(platform, null)).toBe(false);
      expect(showDiscordHandle(platform, '')).toBe(false);
    }
  );

  it('shows a handle kept from before the platform was blanked', () => {
    expect(showDiscordHandle('', 'maker#1234')).toBe(true);
  });
});

describe('discordHandleLabel', () => {
  it('names the platform, trimmed', () => {
    expect(discordHandleLabel(' Slack ')).toEqual({
      key: 'form.discordHandle',
      params: { platform: 'Slack' },
    });
  });

  it.each(['', '  ', null, undefined])(
    'falls back to a generic label when the platform is %j',
    (platform) => {
      expect(discordHandleLabel(platform)).toEqual({
        key: 'form.discordHandleNoPlatform',
      });
    }
  );
});
