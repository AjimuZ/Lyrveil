// lyr-conversation-details: one view of a conversation's details, drawn docked, in the drawer or as the phone page.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
  effect,
  inject,
  input,
  output,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../../../core/i18n/translate-pipe';
import { Translator } from '../../../core/i18n/translator';
import { ObAvatar } from '../../../shared/ui/avatar';
import { ObIcon } from '../../../shared/ui/icon';
import { ObTabs, TabItem } from '../../../shared/ui/tabs';
import { ConversationStore } from '../conversation-store';
import { ConversationDetailsStore, DetailsMode } from './conversation-details-store';
import { DetailsChat } from './details-chat';
import { DetailsMemories } from './details-memories';
import { DetailsOverview } from './details-overview';
import { DetailsRelationship } from './details-relationship';

/**
 * The details of the open chat, after the prototype's (`partials/details.html`, ADR 0057). One markup for the three
 * forms of `ConversationDetailsStore`; `mode` says which one hosts it:
 * - the top: the primary avatar's picture fading into the page, under a bar that turns solid and names the character
 *   once the name has scrolled away. The bar holds **Torna alla chat** and **Modifica il personaggio** on the phone
 *   page, **Apri il profilo** elsewhere, and **Chiudi i dettagli** in the drawer (Esc and the backdrop close it too;
 *   the docked column is closed from the header's **Dettagli**);
 * - the avatar, the name (the page's `h1`, an `h2` beside the chat) and the age with the occupation from the card;
 * - on the page only, the quick actions **Profilo**, **Memoria**, **Immagini** (links) and **Cerca**, which closes the
 *   page and opens the chat's find bar (`find`);
 * - the tabs **Profilo**, **Memoria**, **Relazione** and **Chat** (WAI-ARIA tabs, the choice kept by the store). The
 *   tab bar stays under the top bar while the sections scroll.
 *
 * In a group a row of names under the head chooses the character that all of it is about, except the images and
 * the **Chat** tab.
 *
 * Everything shown is data Lyrveil has. The details read their data each time they are shown and again after each finished
 * reply, while they stay shown.
 */
@Component({
  selector: 'lyr-conversation-details',
  imports: [
    RouterLink,
    TranslatePipe,
    ObAvatar,
    ObIcon,
    ObTabs,
    DetailsChat,
    DetailsMemories,
    DetailsOverview,
    DetailsRelationship,
  ],
  templateUrl: './conversation-details.html',
  styleUrl: './conversation-details.scss',
  host: { '[attr.data-mode]': 'mode()' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ConversationDetails {
  readonly mode = input.required<DetailsMode>();
  /** **Cerca** on the phone page: the screen closes the details and opens its find bar. */
  readonly find = output();

  protected readonly details = inject(ConversationDetailsStore);
  protected readonly conversation = inject(ConversationStore);
  private readonly translator = inject(Translator);
  private readonly head = viewChild<ElementRef<HTMLElement>>('head');
  private readonly bar = viewChild<ElementRef<HTMLElement>>('bar');
  private readonly closeButton = viewChild<ElementRef<HTMLButtonElement>>('close');
  private readonly people = viewChild<ElementRef<HTMLElement>>('people');
  private readonly injector = inject(Injector);

  /** The name has scrolled under the top bar: the bar turns solid and shows the name. */
  protected readonly condensed = signal(false);

  /** The character that the details are about. */
  protected readonly person = computed(() => this.conversation.character(this.details.characterId()));
  protected readonly name = computed(() => this.person().fullName);
  protected readonly tabs = computed<readonly TabItem[]>(() => [
    { id: 'profile', label: this.translator.t('conv.details.tab.profile'), icon: 'user-round' },
    { id: 'memory', label: this.translator.t('conv.details.tab.memory'), icon: 'brain' },
    { id: 'relationship', label: this.translator.t('conv.details.tab.relationship'), icon: 'heart' },
    { id: 'chat', label: this.translator.t('conv.details.tab.chat'), icon: 'message-square-more' },
  ]);
  /** The selected tab's label: the hidden `h2` of the phone page. */
  protected readonly sectionLabel = computed(
    () => this.tabs().find((tab) => tab.id === this.details.section())?.label ?? '',
  );
  /** "21 anni · studentessa d'arte": the age and the occupation from the card, once it is read. */
  protected readonly line = computed(() => {
    const identity = this.details.character().data?.card.identity;
    if (identity === undefined) {
      return '';
    }
    const age = this.translator.t('conv.details.age', { age: identity.age });
    return [age, identity.occupation.trim()].filter((part) => part !== '').join(' · ');
  });

  constructor() {
    // Read while shown, once per opening and again after each finished reply (the relationship, memories and images
    // follow the conversation). A drawer that stays mounted while closed reads nothing.
    effect(() => {
      const shown = this.details.shown();
      const subject = this.details.subject();
      this.conversation.newestFinishedReply();
      if (shown && subject !== null) {
        untracked(() => void this.details.load());
      }
    });
    // The drawer opens with the focus on **Chiudi i dettagli**, once the dialog is shown, rather than on whichever link
    // comes first.
    effect(() => {
      if (this.mode() === 'drawer' && this.details.drawerOpen()) {
        afterNextRender(() => this.closeButton()?.nativeElement.focus(), { injector: this.injector });
      }
    });
  }

  /** Moves the focus to the character that the details are about, in the row that lists those of the group. */
  focusPeople(): void {
    this.people()?.nativeElement.querySelector<HTMLElement>('[aria-pressed="true"]')?.focus();
  }

  protected onScroll(event: Event): void {
    const scroller = event.target as HTMLElement;
    const head = this.head()?.nativeElement;
    const bar = this.bar()?.nativeElement;
    if (head === undefined || bar === undefined) {
      return;
    }
    // The name sits in the head; it is gone once the head's text line has passed under the bar.
    this.condensed.set(scroller.scrollTop > head.offsetTop + head.offsetHeight / 2 - bar.offsetHeight);
  }
}
