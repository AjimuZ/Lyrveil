// lyr-details-answers: who answers a message in the open group, and whether its characters can answer each other.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
  effect,
  inject,
  signal,
  untracked,
  viewChild,
} from '@angular/core';

import { toApiError } from '../../../core/api/api-error';
import { TranslatePipe } from '../../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../../core/i18n/translator';
import { ObIcon } from '../../../shared/ui/icon';
import { GroupReplyMode, automaticAnswers } from '../../chats/chats.model';
import { ConversationStore } from '../conversation-store';

/** The value of the choice that follows how many characters there are. */
const AUTOMATIC = 'automatic';

const AUTOMATIC_NAMES = {
  all: 'conv.details.answers.autoAll',
  some: 'conv.details.answers.autoSome',
} as const satisfies Record<GroupReplyMode, TextKey>;

const HINTS = {
  all: 'conv.details.answers.allHint',
  some: 'newChat.answers.two',
} as const satisfies Record<GroupReplyMode, TextKey>;

/** The two controls, each with its own refusal. */
type Control = 'mode' | 'cross';

/**
 * The two rules of the open group (ADR 0120), each automatic until the user chooses:
 * - **Chi risponde** to a message that calls nobody: everybody or two at a time. The first choice says what the automatic
 *   rule is with the characters that are there now, and the line under the name what the rule in force does.
 * - **Possono rispondersi tra loro**, a switch. The line under it says what the automatic value is, and gives the way
 *   back to it once the user has chosen.
 *
 * A change is saved at once with `PATCH /conversations/{id}` and counts from the next message. One that is refused is put
 * back, and the reason is shown under its control.
 */
@Component({
  selector: 'lyr-details-answers',
  imports: [TranslatePipe, ObIcon],
  templateUrl: './details-answers.html',
  styleUrl: './details-answers.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DetailsAnswers {
  private readonly store = inject(ConversationStore);
  private readonly translator = inject(Translator);
  private readonly injector = inject(Injector);
  private readonly crossSwitch = viewChild.required<ElementRef<HTMLInputElement>>('crossSwitch');

  protected readonly automaticValue = AUTOMATIC;
  protected readonly saving = signal(false);
  /** Which control the last change was refused for, and why; null when it was saved. */
  protected readonly refusal = signal<{ readonly control: Control; readonly text: string } | null>(null);

  private readonly automatic = computed(() => automaticAnswers(this.store.group().length));
  protected readonly automaticName = computed<TextKey>(() => AUTOMATIC_NAMES[this.automatic().mode]);
  protected readonly mode = computed(() => this.store.conversation()?.group_reply_mode ?? this.automatic().mode);
  protected readonly modeHint = computed<TextKey>(() => HINTS[this.mode()]);
  /** The choice in the menu: a mode, or AUTOMATIC. */
  protected readonly choice = computed(() =>
    this.store.conversation()?.group_reply_mode_chosen === true ? this.mode() : AUTOMATIC,
  );
  protected readonly cross = computed(() => this.store.conversation()?.group_cross_replies ?? this.automatic().cross);
  protected readonly crossChosen = computed(() => this.store.conversation()?.group_cross_replies_chosen === true);
  /** What the switch would be by itself, and whether it is. */
  protected readonly crossNote = computed<TextKey>(() => {
    if (this.automatic().cross) {
      return this.crossChosen() ? 'conv.details.cross.chosenOn' : 'conv.details.cross.autoOn';
    }
    return this.crossChosen() ? 'conv.details.cross.chosenOff' : 'conv.details.cross.autoOff';
  });
  private readonly chatId = computed(() => this.store.conversation()?.id ?? null);

  constructor() {
    // The docked panel stays while the chat beside it changes: the reason of a refusal belongs to the chat it was for.
    effect(() => {
      this.chatId();
      untracked(() => this.refusal.set(null));
    });
  }

  /** Sends the choice of the menu. One that is not saved is put back, which keeps the focus on the menu. */
  protected async chooseMode(event: Event): Promise<void> {
    const select = event.target as HTMLSelectElement;
    const { value } = select;
    const mode = value === 'all' || value === 'some' ? value : null;
    if (!(await this.save('mode', () => this.store.setReplyMode(mode)))) {
      select.value = this.choice();
    }
  }

  /** Sends the switch's new state, as `chooseMode` does. */
  protected async toggleCross(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const { checked } = input;
    if (!(await this.save('cross', () => this.store.setCrossReplies(checked)))) {
      input.checked = this.cross();
    }
  }

  /** **Torna all'automatico**: the button goes with the choice, so the focus moves to the switch. */
  protected async resetCross(): Promise<void> {
    if (await this.save('cross', () => this.store.setCrossReplies(null))) {
      afterNextRender(
        () => {
          if (document.activeElement === null || document.activeElement === document.body) {
            this.crossSwitch().nativeElement.focus({ preventScroll: true });
          }
        },
        { injector: this.injector },
      );
    }
  }

  protected refusalOf(control: Control): string | null {
    const refusal = this.refusal();
    return refusal?.control === control ? refusal.text : null;
  }

  /** Saves one change at a time. Resolves to whether it was saved; false too while another one is being saved. */
  private async save(control: Control, work: () => Promise<void>): Promise<boolean> {
    if (this.saving()) {
      return false;
    }
    const chat = this.chatId();
    this.saving.set(true);
    this.refusal.set(null);
    try {
      await work();
      return true;
    } catch (failure) {
      if (chat === this.chatId()) {
        const { detail, textKey } = toApiError(failure);
        this.refusal.set({ control, text: detail ?? this.translator.t(textKey) });
      }
      return false;
    } finally {
      this.saving.set(false);
    }
  }
}
