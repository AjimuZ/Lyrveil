import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { ApiClient } from '../api/api-client';
import { provideApi } from '../api/providers';
import { LAN_PAIR_PATH, LanPairing, PAIRING_LOCATION, isLocalHost, readPairingKey } from './lan-pairing';

const KEY = '0123456789abcdef'.repeat(4);
const LINK = `http://home-pc.local:4200/api/v1/lan/pair/${KEY}`;

describe('readPairingKey', () => {
  it('finds the key in the whole link, in the key alone and around spaces, in lowercase', () => {
    expect(readPairingKey(LINK)).toBe(KEY);
    expect(readPairingKey(KEY)).toBe(KEY);
    expect(readPairingKey(`  ${KEY.toUpperCase()}\n`)).toBe(KEY);
  });

  it('takes the link of the HTTPS address, which `scripts\\lyrveil.cmd phone -CopyLink` copies (ADR 0093)', () => {
    expect(readPairingKey(`https://home-pc.local:4243/api/v1/lan/pair/${KEY}`)).toBe(KEY);
    expect(readPairingKey(`https://192.168.1.20/api/v1/lan/pair/${KEY}\n`)).toBe(KEY);
  });

  it('refuses text with no key, a short or long hexadecimal run, or two keys', () => {
    expect(readPairingKey('')).toBeNull();
    expect(readPairingKey('http://home-pc.local:4200/')).toBeNull();
    expect(readPairingKey(KEY.slice(1))).toBeNull();
    expect(readPairingKey(`${KEY}a`)).toBeNull();
    expect(readPairingKey(`${KEY} ${KEY}`)).toBeNull();
    expect(readPairingKey(KEY.replace('a', 'g'))).toBeNull();
  });
});

describe('isLocalHost', () => {
  it('names the loopback names of the local app only', () => {
    expect(['localhost', '127.0.0.1', '[::1]', 'LOCALHOST'].every(isLocalHost)).toBe(true);
    expect(['home-pc.local', '192.168.1.20', 'localhost.example'].some(isLocalHost)).toBe(false);
  });
});

describe('LanPairing', () => {
  let backend: HttpTestingController;
  const location = { hostname: 'home-pc.local', replace: vi.fn() };

  function setup(hostname: string): LanPairing {
    location.hostname = hostname;
    location.replace.mockClear();
    TestBed.configureTestingModule({
      providers: [provideApi(), provideHttpClientTesting(), { provide: PAIRING_LOCATION, useValue: location }],
    });
    backend = TestBed.inject(HttpTestingController);
    return TestBed.inject(LanPairing);
  }

  afterEach(() => {
    backend.verify();
  });

  it('turns on when an API call is refused on the LAN name, through the error interceptor', () => {
    const pairing = setup('home-pc.local');
    TestBed.inject(ApiClient)
      .get('/conversations')
      .subscribe({ error: () => undefined });
    expect(pairing.needed()).toBe(false);
    backend
      .expectOne('/api/v1/conversations')
      .flush({ code: 'FORBIDDEN_ORIGIN', status: 403 }, { status: 403, statusText: 'Forbidden' });
    expect(pairing.needed()).toBe(true);
  });

  it('stays off for other errors, and for a refusal on a local name', () => {
    const pairing = setup('127.0.0.1');
    pairing.report('NOT_FOUND');
    pairing.report('FORBIDDEN_ORIGIN');
    expect(pairing.needed()).toBe(false);
    location.hostname = 'home-pc.local';
    pairing.report('NETWORK');
    expect(pairing.needed()).toBe(false);
  });

  it('pairs with the key of a pasted link, sent to the pairing path of this origin', async () => {
    const pairing = setup('home-pc.local');
    const result = pairing.pair(`  ${LINK} `);
    const request = backend.expectOne(LAN_PAIR_PATH + KEY);
    expect(request.request.method).toBe('GET');
    expect(request.request.responseType).toBe('text');
    // The pairing link redirects to the app, so the answer that arrives is the page.
    request.flush('<!doctype html>');
    await expect(result).resolves.toBe('paired');
  });

  it('answers invalid without a request, refused on a 403 and network when nothing answers', async () => {
    const pairing = setup('home-pc.local');
    await expect(pairing.pair('not a link')).resolves.toBe('invalid');
    backend.expectNone(() => true);

    const refused = pairing.pair(KEY);
    backend
      .expectOne(LAN_PAIR_PATH + KEY)
      .flush({ code: 'FORBIDDEN_ORIGIN', status: 403 }, { status: 403, statusText: 'Forbidden' });
    await expect(refused).resolves.toBe('refused');

    const silent = pairing.pair(KEY);
    backend.expectOne(LAN_PAIR_PATH + KEY).error(new ProgressEvent('error'));
    await expect(silent).resolves.toBe('network');
  });

  it('restarts the app from its first screen', () => {
    setup('home-pc.local').restart();
    expect(location.replace).toHaveBeenCalledWith('/');
  });
});
