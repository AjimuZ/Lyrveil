// Helpers for the specs that write a new character in the Creator: a picture, and the two models played by the browser.
//
// The fake text model writes no card and the fake ComfyUI depends on the mode switch, so the browser's side of the
// connection plays both jobs. Everything else that the page asks for goes to the real backend.
import { crc32, deflateSync } from 'node:zlib';

/** A chunk of a PNG file: its length, its type, `data` and its checksum. */
export function chunk(type, data) {
  const body = Buffer.concat([Buffer.from(type, 'ascii'), data]);
  const head = Buffer.alloc(4);
  head.writeUInt32BE(data.length);
  const tail = Buffer.alloc(4);
  tail.writeUInt32BE(crc32(body));
  return Buffer.concat([head, body, tail]);
}

/** A grey PNG of 64 by 96 pixels, with the chunks `extra` before its end. */
export function png(...extra) {
  const [width, height] = [64, 96];
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0);
  header.writeUInt32BE(height, 4);
  header[8] = 8; // bit depth
  header[9] = 2; // RGB
  const row = Buffer.concat([Buffer.from([0]), Buffer.alloc(width * 3, 0x9a)]);
  const raw = Buffer.concat(Array.from({ length: height }, () => row));
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', header),
    chunk('IDAT', deflateSync(raw)),
    ...extra,
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

/**
 * Plays the text model, whose draft gives `result` (at least its `card`), and the image model. Returns the bodies of
 * the drafts and portraits that the page asks for.
 */
export async function playModels(page, result) {
  const [drafts, portraits] = [[], []];
  const queued = (id, kind) => ({ id, kind, status: 'queued', queue_position: 1 });
  const ended = { status: 'completed', queue_position: 0, stage: 'render', attempt: 1, max_attempts: 2 };
  const drafted = {
    proposed_fields: ['identity.first_name', 'identity.age', 'visual.hair'],
    character_id: null,
    attempts: 1,
    tags_error: null,
    ...result,
  };
  await page.route('**/api/v1/characters/drafts', async (route) => {
    drafts.push(route.request().postDataJSON());
    await route.fulfill({ status: 202, json: queued('scheda', 'character_draft') });
  });
  await page.route('**/api/v1/characters/portraits', async (route) => {
    portraits.push(route.request().postDataJSON());
    await route.fulfill({ status: 202, json: queued('ritratto', 'image_request') });
  });
  await page.route('**/api/v1/characters/portraits/*', (route) => route.fulfill({ status: 204 }));
  await page.route('**/api/v1/jobs/scheda', (route) =>
    route.fulfill({ json: { ...queued('scheda', 'character_draft'), ...ended, result: drafted } }),
  );
  await page.route('**/api/v1/jobs/ritratto', (route) =>
    route.fulfill({ json: { ...queued('ritratto', 'image_request'), ...ended, result: { seed: 1 } } }),
  );
  await page.route('**/media/portraits/**', (route) => route.fulfill({ body: png(), contentType: 'image/png' }));
  return { drafts, portraits };
}

/** The answer to the request that `method` makes for `path` while `act` runs. */
export async function answerTo(page, method, path, act) {
  const answered = page.waitForResponse(
    (response) => response.request().method() === method && new URL(response.url()).pathname === path,
  );
  await act();
  return (await answered).json();
}

export const save = (page) => page.getByRole('button', { name: 'Salva personaggio' }).click();
