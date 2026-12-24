// Shape of GET /api/v1/lan, HTTPS on the home network (ADR 0093). Written by hand, because the committed OpenAPI
// document does not hold the route.
import { API_BASE_PATH } from '../../core/api/api-client';

/** Where a phone downloads the certificate to install. It answers a device that is not paired too. */
export const LAN_CERTIFICATE_PATH = `${API_BASE_PATH}/lan/certificate`;

/** HTTPS turned off, or the state of the certificate. `expiring` still works, for less than 30 days. */
export type LanHttpsState = 'off' | 'missing' | 'wrong_address' | 'expired' | 'expiring' | 'ready';

export interface LanStatus {
  readonly https: LanHttpsState;
  /** `null` while the access from the home network is off. */
  readonly http_url: string | null;
  /** `null` while HTTPS is off. */
  readonly https_url: string | null;
  /** SHA-256, in uppercase pairs with colons; `null` while HTTPS is off or there is no certificate. */
  readonly fingerprint: string | null;
  readonly expires_at: string | null;
}
