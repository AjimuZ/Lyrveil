// T-SND-04 (P34, ADR 0121): the sound effects, through nginx and the real backend, whose fake runtime answers every
// message. A sent message and its reply are heard once each and not again after a reload, a message that does not leave
// is heard as a failure, a reply in a chat that is not on screen has its own sound, and the switch in **Impostazioni**
// silences them all and survives a reload.
//
// Nothing is played: before the page loads, the audio of the browser is replaced by one that writes down the notes. How
// the sounds are, and whether a phone plays them, is for a person to hear (docs/pending-checks.md).
import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';
import { bubble, openChat, sendText, startChatWithNewCharacter, uniqueName } from '../support/chats.mjs';

const REPLY = 'Ciao, sono qui.';

/** The first notes of each sound in hertz, rounded (core/audio/sound-recipes.ts), the longest first. */
const SOUNDS = [
  ['photo', [659, 880, 1109]],
  ['received', [659, 988]],
  ['arrived', [988, 1319]],
  ['alert', [494, 370]],
  ['sent', [523]],
];

/** Replaces the audio of the pages that `page` loads from now on. Each one starts with nothing heard. */
async function countSounds(page) {
  await page.addInitScript(() => {
    window.playedNotes = [];
    window.audioOpen = false;
    const nothing = () => undefined;
    const value = () => ({
      setValueAtTime: nothing,
      linearRampToValueAtTime: nothing,
      exponentialRampToValueAtTime: nothing,
      setTargetAtTime: nothing,
      cancelScheduledValues: nothing,
    });
    window.AudioContext = class {
      destination = {};

      get currentTime() {
        return performance.now() / 1000;
      }

      resume() {
        window.audioOpen = true;
        return Promise.resolve();
      }

      suspend() {
        return Promise.resolve();
      }

      close() {
        return Promise.resolve();
      }

      createGain() {
        return { gain: value(), connect: (target) => target };
      }

      createOscillator() {
        let pitch = 0;
        return {
          frequency: { ...value(), setValueAtTime: (hertz) => void (pitch = hertz) },
          connect: (target) => target,
          start: () => void window.playedNotes.push(Math.round(pitch)),
          stop: nothing,
        };
      }
    };
  });
}

/** The sounds that the page has played since it was loaded, in order. */
async function heard(page) {
  // Every note has its octave after it, which tells nothing.
  const notes = (await page.evaluate(() => window.playedNotes)).filter((_, index) => index % 2 === 0);
  const names = [];
  while (notes.length > 0) {
    const [name, first] = SOUNDS.find(([, pitches]) => pitches.every((pitch, index) => pitch === notes[index])) ?? [];
    expect(name, `a sound that starts with ${notes.slice(0, 3).join(', ')} Hz`).toBeDefined();
    names.push(name);
    notes.splice(0, first.length);
  }
  return names;
}

test('a message, its reply and a failure are heard once, and a reload plays nothing (T-SND-04)', async ({ page }) => {
  await countSounds(page);
  await page.goto('/chats');
  const name = uniqueName('Sonia');
  await startChatWithNewCharacter(page, name);
  const id = await openChat(page, name);
  expect(await heard(page)).toEqual([]);

  await sendText(page, 'Ci sei?');
  await expect(bubble(page, REPLY)).toBeVisible();
  await expect.poll(() => heard(page)).toEqual(['sent', 'received']);

  // Two messages in the same instant are one sound, and this browser is faster than any hand: the first one rests before.
  await page.waitForFunction((since) => performance.now() - since > 400, await page.evaluate(() => performance.now()));
  await page.route(`**/api/v1/conversations/${id}/messages`, async (route) => {
    if (route.request().method() !== 'POST') {
      return route.fallback();
    }
    // The message is seen on its way before it is refused, as on a real network.
    await expect.poll(() => heard(page)).toEqual(['sent', 'received', 'sent']);
    return route.abort();
  });
  await sendText(page, 'E adesso?');
  await expect.poll(() => heard(page)).toEqual(['sent', 'received', 'sent', 'alert']);
  await page.unroute(`**/api/v1/conversations/${id}/messages`);

  // The history is no news. The reply that follows in another chat is, and it is the first thing heard since.
  await page.reload();
  await expect(bubble(page, REPLY)).toBeVisible();
  await page.getByRole('link', { name: 'Chat', exact: true }).click();
  const row = page.getByRole('list', { name: 'Conversazioni' }).getByRole('listitem').filter({ hasText: name });
  await expect(row).toBeVisible();
  // The sounds load beside the first screen, and nothing on it tells when: the touch that opens them comes after them.
  await expect(async () => {
    await page.getByRole('heading', { level: 1, name: 'Chat', exact: true }).click({ timeout: 1000 });
    expect(await page.evaluate(() => window.audioOpen)).toBe(true);
  }).toPass({ timeout: 15_000 });
  const sent = await page.request.post(`/api/v1/conversations/${id}/messages`, { data: { content: 'Sei ancora lì?' } });
  expect(sent.status()).toBe(202);
  await expect(row.getByTestId('chat-unread')).toHaveAccessibleName('1 messaggio non letto', { timeout: 30_000 });
  await expect.poll(() => heard(page)).toEqual(['arrived']);
});

test('Effetti sonori is on at first, silences every sound and survives a reload (T-SND-04)', async ({ page }) => {
  await countSounds(page);
  await page.goto('/settings');
  const effects = page.getByRole('switch', { name: 'Effetti sonori' });
  const volume = page.getByLabel('Volume degli effetti');
  await expect(effects).toBeChecked();
  await expect(volume).toHaveValue('normal');
  await page.getByRole('button', { name: 'Prova i suoni' }).click();
  await expect.poll(() => heard(page)).toEqual(['sent', 'received']);
  expect(await axeViolations(page)).toEqual([]);

  await effects.click();
  await expect(effects).not.toBeChecked();
  await expect(volume).toHaveCount(0);
  await page.reload();
  await expect(effects).not.toBeChecked();

  await page.getByRole('link', { name: 'Chat', exact: true }).click();
  const name = uniqueName('Muta');
  await startChatWithNewCharacter(page, name);
  await openChat(page, name);
  await sendText(page, 'Ci sei?');
  await expect(bubble(page, REPLY)).toBeVisible();
  expect(await heard(page)).toEqual([]);

  // On again: the choice holds at once, and says what it sounds like.
  await page.getByRole('navigation').getByRole('link', { name: 'Impostazioni', exact: true }).click();
  await effects.click();
  await expect(volume).toBeVisible();
  await expect.poll(() => heard(page)).toEqual(['sent', 'received']);
});
