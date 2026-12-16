// lyr-details-failure: the note a part of the details shows when it could not be read, with a retry.
import { ChangeDetectionStrategy, Component, inject, input } from '@angular/core';

import { ApiError } from '../../../core/api/api-error';
import { TranslatePipe } from '../../../core/i18n/translate-pipe';
import { ConversationDetailsStore } from './conversation-details-store';

/** Says the part could not be read (the server's own words when it gave some); **Riprova** reads the details again. */
@Component({
  selector: 'lyr-details-failure',
  imports: [TranslatePipe],
  template: `
    <p class="failure" role="status">
      <span>{{ error().detail ?? ('conv.details.failed' | t) }}</span>
      <button type="button" class="ob-btn ob-btn--secondary ob-btn--sm" (click)="details.load()">
        {{ 'chats.retry' | t }}
      </button>
    </p>
  `,
  styleUrl: './details-failure.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DetailsFailure {
  readonly error = input.required<ApiError>();
  protected readonly details = inject(ConversationDetailsStore);
}
