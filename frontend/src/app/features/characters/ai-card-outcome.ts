// lyr-ai-card-outcome: what the user has to know of a character that was written from the Character Card of another
// application, above its form (ADR 0119).
import { ChangeDetectionStrategy, Component, inject } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { AiCardStart } from './ai-card-start';

/**
 * Speaks of the `origin` that the Creator's `AiCardStart` holds, and shows nothing without one: that the model read
 * only the beginning of a long card, and why the picture that the user chose is not the portrait.
 */
@Component({
  selector: 'lyr-ai-card-outcome',
  imports: [TranslatePipe],
  templateUrl: './ai-card-outcome.html',
  styleUrl: './ai-card-outcome.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AiCardOutcome {
  protected readonly start = inject(AiCardStart);
}
