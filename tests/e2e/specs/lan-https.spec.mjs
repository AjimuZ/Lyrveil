// T-VOC-01, HTTPS on the home network (ADR 0093), against the real certificate that the one-shot service made: a device
// that is not paired gets the certificate and nothing else, the certificate alone vouches for the address, and a paired
// browser gets a secure page, where the microphone exists, with its live events. The page Microfono dal telefono shows
// that same certificate.
import { X509Certificate } from 'node:crypto';
import http from 'node:http';
import https from 'node:https';

import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';

const httpPort = process.env.LYRVEIL_TEST_HTTP_PORT || '14200';
const httpsPort = process.env.LYRVEIL_TEST_HTTPS_PORT || '14243';
// LYRVEIL_LAN_ADDRESS and LYRVEIL_LAN_KEY of compose.test.yaml.
const NAME = 'lan-device.test';
const HTTP = `http://${NAME}:${httpPort}`;
const HTTPS = `https://${NAME}:${httpsPort}`;
const KEY = 'fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210';

test.use({
  launchOptions: { args: [`--host-resolver-rules=MAP ${NAME} 127.0.0.1`] },
  // The browser of the test does not have the certificate installed. That it is valid is checked below, with Node.js.
  ignoreHTTPSErrors: true,
});

/** Sends a GET for `url` to this computer, with the test name in Host, and resolves to its status, headers and body. */
function get(url, options = {}) {
  const { protocol, port, pathname, host } = new URL(url);
  const client = protocol === 'https:' ? https : http;
  return new Promise((resolve, reject) => {
    const request = client.get(
      { host: '127.0.0.1', port, path: pathname, headers: { Host: host }, servername: NAME, agent: false, ...options },
      (answer) => {
        const parts = [];
        answer.on('data', (part) => parts.push(part));
        answer.on('end', () =>
          resolve({ status: answer.statusCode, headers: answer.headers, body: Buffer.concat(parts).toString() }),
        );
      },
    );
    request.on('error', reject);
  });
}

test('an unpaired device gets the certificate, which vouches for this address and no other', async () => {
  const certificate = await get(`${HTTP}/api/v1/lan/certificate`);
  expect(certificate.status).toBe(200);
  expect(certificate.headers['content-type']).toBe('application/x-x509-ca-cert');
  expect(certificate.headers['content-disposition']).toBe('attachment; filename="lyrveil.crt"');
  expect(certificate.body).toContain('BEGIN CERTIFICATE');
  expect(certificate.body).not.toContain('PRIVATE KEY');
  // nginx hands this path to the backend, which refuses it, and does not redirect it to one with a slash.
  expect((await get(`${HTTP}/api/v1/lan`)).status).toBe(403);
  expect((await get(`${HTTP}/api/v1/conversations`)).status).toBe(403);

  const ca = certificate.body;
  const page = await get(`${HTTPS}/`, { ca });
  expect(page.status).toBe(200);
  expect((await get(`${HTTPS}/api/v1/conversations`, { ca })).status).toBe(403);
  await expect(get(`${HTTPS}/`)).rejects.toThrow(/certificate/);
  await expect(get(`${HTTPS}/`, { ca, servername: 'bank.example' })).rejects.toThrow(/bank\.example/);
  // The client is willing to speak the old versions, so it is the server that refuses them.
  const old = { minVersion: 'TLSv1', maxVersion: 'TLSv1.1', ciphers: 'DEFAULT@SECLEVEL=0' };
  await expect(get(`${HTTPS}/`, { ca, ...old })).rejects.toThrow(/protocol version/);
});

test('the page has the same headers as over HTTP, and never Strict-Transport-Security', async () => {
  const ca = (await get(`${HTTP}/api/v1/lan/certificate`)).body;
  const [plain, secure] = [await get(`${HTTP}/`), await get(`${HTTPS}/`, { ca })];
  const names = ['content-security-policy', 'permissions-policy', 'x-content-type-options', 'referrer-policy'];
  for (const name of [...names, 'cross-origin-opener-policy', 'cross-origin-resource-policy', 'cache-control']) {
    expect(secure.headers[name], name).toBeTruthy();
    expect(secure.headers[name], name).toBe(plain.headers[name]);
  }
  expect(secure.headers['strict-transport-security']).toBeUndefined();
});

test('http:// typed with the HTTPS port leads to HTTPS', async () => {
  const answer = await get(`http://${NAME}:${httpsPort}/chats`);
  expect(answer.status).toBe(307);
  expect(answer.headers['location']).toBe(`${HTTPS}/chats`);
});

test('a device pairs on the HTTPS address and gets a secure page with its events', async ({ page, context }) => {
  // Paired over HTTP first, as the owner's phone is: the HTTPS address still asks for its own pairing.
  await page.goto(`${HTTP}/api/v1/lan/pair/${KEY}`);
  await expect(page.getByRole('heading', { level: 1, name: 'Chat', exact: true })).toBeVisible();
  expect(await page.evaluate(() => window.isSecureContext)).toBe(false);

  await page.goto(`${HTTPS}/`);
  await expect(page.getByRole('heading', { level: 1, name: 'Abbina questo dispositivo' })).toBeVisible();
  await page.getByRole('textbox', { name: 'Link di abbinamento' }).fill(`${HTTPS}/api/v1/lan/pair/${KEY}`);
  await Promise.all([page.waitForEvent('load'), page.getByRole('button', { name: 'Abbina', exact: true }).click()]);
  await expect(page).toHaveURL(`${HTTPS}/chats`);
  await expect(page.getByRole('heading', { level: 1, name: 'Chat', exact: true })).toBeVisible();

  const cookies = await context.cookies(HTTPS);
  const cookie = cookies.find(({ name }) => name === '__Host-lyrveil_lan');
  expect(cookie).toMatchObject({ secure: true, httpOnly: true, sameSite: 'Strict', path: '/', domain: NAME });

  // What the voice messages need: without a secure page the browser has no microphone at all.
  const secure = await page.evaluate(() => ({
    context: window.isSecureContext,
    microphone: typeof navigator.mediaDevices?.getUserMedia,
  }));
  expect(secure).toEqual({ context: true, microphone: 'function' });

  // The WebSocket upgrade, its Origin and its cookie pass through both servers, and the content policy allows it.
  const first = await page.evaluate(
    () =>
      new Promise((resolve, reject) => {
        const socket = new WebSocket(`wss://${location.host}/ws`);
        socket.onmessage = ({ data }) => {
          socket.close();
          resolve(JSON.parse(data).type);
        };
        socket.onerror = () => reject(new Error('the WebSocket did not open'));
      }),
  );
  expect(first).toBe('connected');
});

test('Microfono dal telefono shows this certificate, and whether the page can use the microphone', async ({ page }) => {
  const certificate = (await get(`${HTTP}/api/v1/lan/certificate`)).body;

  // On the computer, in the narrowest window: the address and the fingerprint are long and have no spaces.
  await page.setViewportSize({ width: 320, height: 640 });
  await page.goto('/settings');
  await page.getByRole('link', { name: /^Microfono dal telefono/ }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Microfono dal telefono' })).toBeVisible();
  const state = page.getByRole('region', { name: 'Stato', exact: true });
  await expect(state).toContainText('Il certificato è pronto');
  await expect(state).toContainText(HTTPS);
  await expect(state).toContainText(new X509Certificate(certificate).fingerprint256);
  await expect(state).toContainText('La pagina è sicura');
  const sideways = await page.evaluate(() => {
    const content = document.querySelector('main.content');
    return [document.documentElement, content].map((element) => element.scrollWidth - element.clientWidth);
  });
  expect(sideways).toEqual([0, 0]);
  expect(await axeViolations(page)).toEqual([]);

  const download = await page.getByRole('link', { name: 'Scarica il certificato' }).getAttribute('href');
  expect(await (await page.request.get(download)).text()).toBe(certificate);

  // On a phone, on each of its two addresses.
  await page.goto(`${HTTP}/api/v1/lan/pair/${KEY}`);
  await page.goto(`${HTTP}/settings/phone`);
  await expect(state).toContainText('La pagina è in HTTP');
  await page.goto(`${HTTPS}/api/v1/lan/pair/${KEY}`);
  await page.goto(`${HTTPS}/settings/phone`);
  await expect(state).toContainText('La pagina è sicura');
});
