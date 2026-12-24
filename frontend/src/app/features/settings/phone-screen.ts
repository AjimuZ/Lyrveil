// Microfono dal telefono, under screen 8 of docs/frontend.md: the state of HTTPS on the home network and the steps that
// open Lyrveil on a phone with its microphone (ADR 0093).
import { DOCUMENT, NgTemplateOutlet } from '@angular/common';
import { ChangeDetectionStrategy, Component, InjectionToken, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { ApiError, toApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { ObIcon } from '../../shared/ui/icon';
import { ObSkeleton } from '../../shared/ui/skeleton';
import { LAN_CERTIFICATE_PATH, LanHttpsState, LanStatus } from './lan-status.model';

/** Whether this page is a secure context, the only one where a browser gives the microphone; tests replace it. */
export const SECURE_PAGE = new InjectionToken<boolean>('SECURE_PAGE', {
  providedIn: 'root',
  factory: () => inject(DOCUMENT).defaultView?.isSecureContext ?? false,
});

/** Turns HTTPS on, and repairs it when it runs again (docs/operations.md, `scripts\lyrveil.cmd phone`). */
const PHONE_COMMAND = '.\\scripts\\lyrveil.cmd phone';
/** The same, and it copies the pairing link. The app cannot show the link, because the LAN key never leaves `.env`. */
const COPY_LINK_COMMAND = `${PHONE_COMMAND} -CopyLink`;

const STATE_TEXT = {
  off: 'phone.state.off',
  missing: 'phone.state.missing',
  wrong_address: 'phone.state.wrongAddress',
  expired: 'phone.state.expired',
  expiring: 'phone.state.expiring',
  ready: 'phone.state.ready',
} as const satisfies Record<LanHttpsState, TextKey>;

const IPHONE_STEPS = [
  'phone.iphone.download',
  'phone.iphone.install',
  'phone.iphone.trust',
  'phone.iphone.open',
  'phone.iphone.icon',
  'phone.iphone.pair',
] as const satisfies readonly TextKey[];

const ANDROID_STEPS = [
  'phone.android.download',
  'phone.android.install',
  'phone.android.warning',
  'phone.android.open',
  'phone.android.icon',
] as const satisfies readonly TextKey[];

const HELP = ['phone.help.closed', 'phone.help.unsafe', 'phone.help.microphone'] as const satisfies readonly TextKey[];

/**
 * The page is read on the computer and on the phone. It shows what `GET /lan` knows: the settings and the certificate,
 * not whether the HTTPS service runs, so the last card says what to check when the address does not open. While the
 * certificate cannot serve the page shows only the command that makes one; the steps for the phone need a certificate.
 * The command runs on the computer, so **Controlla di nuovo** reads the state again and keeps what is on screen until
 * the answer arrives.
 */
@Component({
  selector: 'lyr-phone-screen',
  imports: [NgTemplateOutlet, RouterLink, TranslatePipe, ObIcon, ObSkeleton],
  templateUrl: './phone-screen.html',
  styleUrl: './phone-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PhoneScreen implements OnInit {
  private readonly api = inject(ApiClient);
  private readonly translator = inject(Translator);

  protected readonly securePage = inject(SECURE_PAGE);
  protected readonly certificatePath = LAN_CERTIFICATE_PATH;
  protected readonly phoneCommand = PHONE_COMMAND;
  protected readonly copyLinkCommand = COPY_LINK_COMMAND;
  protected readonly stateText = STATE_TEXT;
  protected readonly phones = [
    { id: 'iphone', title: 'phone.iphone.title', steps: IPHONE_STEPS },
    { id: 'android', title: 'phone.android.title', steps: ANDROID_STEPS },
  ] as const;
  protected readonly help = HELP;

  protected readonly status = signal<LanStatus | null>(null);
  protected readonly loading = signal(false);
  protected readonly error = signal<ApiError | null>(null);
  /** The command just copied, or null. */
  protected readonly copied = signal<string | null>(null);

  /** Whether a phone can use the certificate now. */
  protected readonly usable = computed(() => {
    const state = this.status()?.https;
    return state === 'ready' || state === 'expiring';
  });

  /** The last day of the certificate, or null while there is none. */
  protected readonly expiry = computed(() => {
    const expiresAt = this.status()?.expires_at ?? null;
    return expiresAt === null
      ? null
      : new Intl.DateTimeFormat(this.translator.locale(), { dateStyle: 'long' }).format(new Date(expiresAt));
  });

  ngOnInit(): void {
    void this.load();
  }

  /** Reads the state. A failure leaves the last state on screen. While a read runs another one does not start. */
  protected async load(): Promise<void> {
    if (this.loading()) {
      return;
    }
    this.loading.set(true);
    try {
      this.status.set(await firstValueFrom(this.api.get<LanStatus>('/lan')));
      this.error.set(null);
    } catch (failure) {
      this.error.set(toApiError(failure));
    } finally {
      this.loading.set(false);
    }
  }

  /** Copies `command`. A page over HTTP has no clipboard: the command stays on screen and the button does not confirm. */
  protected async copy(command: string): Promise<void> {
    try {
      await navigator.clipboard.writeText(command);
      this.copied.set(command);
    } catch {
      this.copied.set(null);
    }
  }
}
