// lyr-details-overview: the Profilo tab of the details: who the character is, the state of the chat, its recent events
// and its newest images.
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../../../core/i18n/translate-pipe';
import { Translator } from '../../../core/i18n/translator';
import { ObIcon } from '../../../shared/ui/icon';
import { PhotoViewer } from '../../gallery/photo-viewer';
import { ViewerPhoto, photoFileName, photoMoment } from '../../gallery/photo.model';
import { ConversationStore } from '../conversation-store';
import { ConversationDetailsStore } from './conversation-details-store';
import { DetailsFailure } from './details-failure';
import { capitalized, dayText } from './details-text';

/** How many recent events the card lists. */
const EVENTS = 3;

/**
 * - **Chi è**: the card's narrative identity (its biography when that is empty), with **Apri il profilo**.
 * - **Stato attuale**, once the chat's state has been written by an analysis: **Relazione** (the familiarity band in
 *   words and a bar), and **Umore**, **Argomento** and **Obiettivo** when the state names them. Before that, a note.
 * - **Eventi recenti**: the state's recent events, with **Vedi tutti** to the Eventi tab of the Memory Studio.
 * - **Immagini della chat**: the newest images, each opening full screen (`lyr-photo-viewer`) with **Apri in Immagini**,
 *   and **Vedi tutte** to the gallery filtered on the character.
 */
@Component({
  selector: 'lyr-details-overview',
  imports: [RouterLink, TranslatePipe, ObIcon, DetailsFailure, PhotoViewer],
  templateUrl: './details-overview.html',
  styleUrl: './details-overview.scss',
  // The relation bar's fill: the familiarity value as a percentage, which the stylesheet hands to `.ob-bar`.
  host: { '[style.--relation]': 'relation()' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DetailsOverview {
  protected readonly details = inject(ConversationDetailsStore);
  protected readonly conversation = inject(ConversationStore);
  private readonly translator = inject(Translator);

  protected readonly person = computed(() => this.conversation.character(this.details.characterId()));
  protected readonly who = computed(() => {
    const identity = this.details.character().data?.card.identity;
    return (identity?.narrative_identity.trim() || identity?.biography.trim()) ?? '';
  });
  protected readonly state = computed(() => this.details.relationship().data?.state ?? null);
  protected readonly relation = computed(() => `${this.state()?.values.familiarity ?? 0}%`);
  protected readonly band = computed(() => capitalized(this.state()?.bands.familiarity ?? ''));
  protected readonly goal = computed(() => this.state()?.goals[0] ?? null);
  protected readonly events = computed(() =>
    (this.state()?.recent_events ?? [])
      .slice(0, EVENTS)
      .map((event) => ({ ...event, when: this.when(event.occurred_at) })),
  );
  protected readonly images = computed(() =>
    this.details.images().data.map((image) => ({
      ...image,
      label: this.translator.t('conv.details.imageOpen', { date: this.when(image.created_at) }),
    })),
  );
  /** The id of the image open full screen, or null. */
  protected readonly viewed = signal<string | null>(null);
  /** The character that sent the open image, whose gallery holds it. */
  protected readonly sender = computed(
    () => this.conversation.character(this.details.images().data.find((image) => image.id === this.viewed())?.character_id).id,
  );
  protected readonly photos = computed<readonly ViewerPhoto[]>(() =>
    this.details.images().data.map((image) => ({
      id: image.id,
      url: image.url,
      alt: image.user_request,
      name: this.conversation.character(image.character_id).fullName,
      avatarUrl: this.conversation.character(image.character_id).avatarUrl,
      when: photoMoment(image.created_at, new Date(), this.translator),
      kind: '',
      fileName: photoFileName(image.id, image.created_at),
    })),
  );

  private when(iso: string): string {
    return dayText(iso, new Date(), this.translator);
  }
}
