// Pairing from inside the app on the home network (ADR 0053): notices an unpaired device and pairs it with the link.
import { DOCUMENT } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { InjectionToken, Injectable, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { API_BASE_PATH } from '../api/api-client';
import { toApiError } from '../api/api-error';

/** The pairing path of the backend, followed by the LAN key (`LAN_PAIR_PATH` in `api/security.py`). */
export const LAN_PAIR_PATH = `${API_BASE_PATH}/lan/pair/`;

// The LAN key of `.env`: a run of exactly 64 hexadecimal characters, so a longer run is no key.
const LAN_KEY = /(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])/gi;

// The names under which the app is the local one of ADR 0017, which never needs pairing.
const LOCAL_HOSTS = new Set(['localhost', '127.0.0.1', '[::1]', '::1']);

/** The parts of the page's `Location` that pairing reads and drives; tests replace it. */
export type PairingLocation = Pick<Location, 'hostname' | 'replace'>;

/** The page's location, or `null` where there is no window. */
export const PAIRING_LOCATION = new InjectionToken<PairingLocation | null>('PAIRING_LOCATION', {
  providedIn: 'root',
  factory: () => inject(DOCUMENT).defaultView?.location ?? null,
});

/** The result of a pairing attempt: done, text without a key, key refused by the backend, or no answer. */
export type PairingResult = 'paired' | 'invalid' | 'refused' | 'network';

/**
 * Returns the LAN key in `text`, which is either the whole pairing link or the key alone, lowercase; `null` when the
 * text holds no run of exactly 64 hexadecimal characters, or holds more than one, since then the key is ambiguous.
 */
export function readPairingKey(text: string): string | null {
  const found = [...text.matchAll(LAN_KEY)].map((match) => match[0].toLowerCase());
  return found.length === 1 ? (found[0] ?? null) : null;
}

/** True when `hostname` is a name of the local app (loopback), where a refusal never means "not paired". */
export function isLocalHost(hostname: string): boolean {
  return LOCAL_HOSTS.has(hostname.toLowerCase());
}

/**
 * The pairing state of this browser. The backend refuses every API call from an unpaired device on the LAN host with
 * `403 FORBIDDEN_ORIGIN`, the same answer as a foreign Host, so the client cannot tell the two apart: a refusal on any
 * name other than the local ones turns `needed` on, and the shell then shows the pairing screen instead of the app.
 *
 * This exists for an app added to the phone's Home Screen: it keeps its own cookies, apart from the browser's, and has
 * no address bar to open the pairing link in, so it is paired from here. `needed` never turns off by itself: after a
 * successful `pair` the screen calls `restart`, and the reloaded app starts again with the cookie.
 */
@Injectable({ providedIn: 'root' })
export class LanPairing {
  private readonly http = inject(HttpClient);
  private readonly location = inject(PAIRING_LOCATION);
  private readonly needs = signal(false);

  /** True once an API call was refused on a non-local name. */
  readonly needed = this.needs.asReadonly();

  /** Records a failed API call; only `FORBIDDEN_ORIGIN` away from the local names marks the device as unpaired. */
  report(code: string): void {
    const hostname = this.location?.hostname ?? 'localhost';
    if (code === 'FORBIDDEN_ORIGIN' && !isLocalHost(hostname)) {
      this.needs.set(true);
    }
  }

  /**
   * Pairs this browser with the key found in `text` (see `readPairingKey`). The pairing link answers with the cookie
   * and a redirect to the app, which `fetch` follows; the cookie lands in this app's own store. The key is sent only
   * to this origin and is never kept. Never throws: every failure is a `PairingResult`.
   */
  async pair(text: string): Promise<PairingResult> {
    const key = readPairingKey(text);
    if (key === null) {
      return 'invalid';
    }
    try {
      await firstValueFrom(this.http.get(LAN_PAIR_PATH + key, { responseType: 'text' }));
      return 'paired';
    } catch (error: unknown) {
      return toApiError(error).code === 'NETWORK' ? 'network' : 'refused';
    }
  }

  /** Starts the app again from its first screen, now with the pairing cookie. */
  restart(): void {
    this.location?.replace('/');
  }
}
