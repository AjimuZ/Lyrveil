// lyr-details-relationship: the Relazione tab of the details: the relationship in words, its changes, and the numbers
// in an advanced section.
import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../../core/i18n/translator';
import { ObGauge } from '../../../shared/ui/gauge';
import { ObIcon } from '../../../shared/ui/icon';
import { IconName } from '../../../shared/ui/icon-names';
import { RELATIONSHIP_DIMENSIONS } from '../../memory/memory.model';
import { ConversationStore } from '../conversation-store';
import { ConversationDetailsStore } from './conversation-details-store';
import { DetailsFailure } from './details-failure';
import { capitalized, dayText } from './details-text';

/** How many changes the card lists. */
const CHANGES = 4;

/** The label of each change kind the server writes (the Memory Studio's words). */
const CHANGE_LABEL: Readonly<Record<string, TextKey>> = {
  relationship_change: 'memory.change.relationship_change',
  emotion_change: 'memory.change.emotion_change',
  thread_opened: 'memory.change.thread_opened',
  thread_closed: 'memory.change.thread_closed',
  goal_change: 'memory.change.goal_change',
  narrative_change: 'memory.change.narrative_change',
  user_correction: 'memory.change.user_correction',
};

/** The icon of a change's kind; the kinds without one show the relationship's. */
const CHANGE_ICON: Readonly<Record<string, IconName>> = {
  emotion_change: 'smile',
  goal_change: 'target',
  thread_opened: 'message-square-text',
  thread_closed: 'message-square-text',
  narrative_change: 'scroll-text',
  user_correction: 'pencil',
};

/**
 * **Com'è il rapporto**: the narrative (or the bands in words), then the four dimensions, each with its band and a
 * gauge that only repeats it. **Cambiamenti nella vostra storia**: the newest applied changes with their reason, kind
 * and day, with **Vedi tutti** to the Rapporto tab of the Memory Studio. **Valori numerici (avanzato)**: the numbers,
 * folded. Before an analysis has written the state, a note says so.
 */
@Component({
  selector: 'lyr-details-relationship',
  imports: [RouterLink, TranslatePipe, ObGauge, ObIcon, DetailsFailure],
  templateUrl: './details-relationship.html',
  styleUrl: './details-relationship.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DetailsRelationship {
  protected readonly details = inject(ConversationDetailsStore);
  protected readonly conversation = inject(ConversationStore);
  private readonly translator = inject(Translator);

  protected readonly state = computed(() => this.details.relationship().data?.state ?? null);
  protected readonly dimensions = computed(() => {
    const state = this.state();
    return state === null
      ? []
      : RELATIONSHIP_DIMENSIONS.map((dimension) => ({
          dimension,
          name: `memory.dimension.${dimension}` as TextKey,
          words: capitalized(state.bands[dimension]),
          value: state.values[dimension],
          tone: dimension === 'tension' ? ('amber' as const) : ('pink' as const),
        }));
  });
  protected readonly changes = computed(() => {
    const now = new Date();
    return (this.details.relationship().data?.changes ?? [])
      .filter((change) => change.status === 'applied')
      .slice(0, CHANGES)
      .map((change) => {
        const label = CHANGE_LABEL[change.event_kind];
        return {
          id: change.id,
          reason: change.reason,
          relation: change.event_kind === 'relationship_change',
          icon: CHANGE_ICON[change.event_kind] ?? ('activity' as IconName),
          kind: label === undefined ? '' : this.translator.t(label),
          when: dayText(change.created_at, now, this.translator),
        };
      });
  });
}
