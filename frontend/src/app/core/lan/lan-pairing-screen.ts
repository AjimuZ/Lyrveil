// The screen that pairs this device from inside the app, shown instead of the shell while it is unpaired (ADR 0053).
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';

import { TranslatePipe } from '../i18n/translate-pipe';
import { TextKey } from '../i18n/translator';
import { BrandMark } from '../shell/brand-mark';
import { ObIcon } from '../../shared/ui/icon';
import { LanPairing, PairingResult } from './lan-pairing';

// The message under the field for each failed attempt.
const FAILURE_TEXT: Readonly<Record<Exclude<PairingResult, 'paired'>, TextKey>> = {
  invalid: 'lan.invalid',
  refused: 'lan.refused',
  network: 'error.network',
};

/**
 * One field for the pairing link (or the key alone) and a button. A good link reloads the app with the cookie; a bad
 * one leaves the text in place with the reason under the field. The text is never stored.
 */
@Component({
  selector: 'lyr-lan-pairing-screen',
  imports: [TranslatePipe, BrandMark, ObIcon],
  templateUrl: './lan-pairing-screen.html',
  styleUrl: './lan-pairing-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class LanPairingScreen {
  private readonly pairing = inject(LanPairing);

  protected readonly text = signal('');
  protected readonly busy = signal(false);
  protected readonly failure = signal<TextKey | null>(null);

  protected edit(event: Event): void {
    this.text.set((event.target as HTMLInputElement).value);
    this.failure.set(null);
  }

  protected async submit(event: Event): Promise<void> {
    event.preventDefault();
    if (this.busy()) {
      return;
    }
    this.busy.set(true);
    const result = await this.pairing.pair(this.text());
    if (result === 'paired') {
      this.pairing.restart();
      return;
    }
    this.busy.set(false);
    this.failure.set(FAILURE_TEXT[result]);
  }
}
