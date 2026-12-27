// lyr-conversation-composer: the message field with Chiedi una foto and Invia, or the microphone (docs/frontend.md,
// screen 2).
import { ChangeDetectionStrategy, Component, ElementRef, computed, inject, input, output, viewChild } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { ObIcon } from '../../shared/ui/icon';
import { MAX_MESSAGE_CHARS } from './conversation.model';

/** The counter shows from this many characters, so the composer is quiet until the limit is near. */
export const COUNTER_FROM = 7000;

/**
 * The composer of the open chat, after the prototype's: one growing field with **Chiedi una foto** inside it, and the
 * round **Invia**, which is disabled while the text is blank or longer than `MAX_MESSAGE_CHARS`. The counter appears
 * from `COUNTER_FROM` characters and turns into the refusal over the limit; the field names it in
 * `aria-describedby`, so a screen reader hears it with the field. With `canRecord` the microphone takes the place of
 * **Invia** while there is nothing to send, and asks for a recording with `record`. What the screen puts inside the
 * element stands in the field, before **Chiedi una foto**: in a group that is **Fai parlare** (`lyr-speak-menu`).
 *
 * The conversation screen owns the text (`draft`, kept per chat) and what the keys do: Enter emits `send`, Shift+Enter
 * keeps the browser's new line, Enter that confirms an input-method choice does nothing, and ArrowUp in an empty field
 * emits `editLast` with the event, which the screen cancels when it opens the editor of the user's last message.
 */
@Component({
  selector: 'lyr-conversation-composer',
  imports: [TranslatePipe, ObIcon],
  templateUrl: './conversation-composer.html',
  styleUrl: './conversation-composer.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ConversationComposer {
  readonly draft = input.required<string>();
  /** Whether a voice message can be recorded in this chat now. */
  readonly canRecord = input(false);

  readonly draftChange = output<string>();
  readonly send = output();
  readonly editLast = output<KeyboardEvent>();
  readonly askPhoto = output();
  readonly record = output();

  private readonly translator = inject(Translator);
  private readonly field = viewChild.required<ElementRef<HTMLTextAreaElement>>('field');

  protected readonly tooLong = computed(() => this.draft().length > MAX_MESSAGE_CHARS);
  protected readonly blank = computed(() => this.draft().trim() === '');
  protected readonly canSend = computed(() => !this.blank() && !this.tooLong());
  /** The refusal over the limit, the counter from `COUNTER_FROM`, otherwise '' (the pill is then hidden). */
  protected readonly counterText = computed(() => {
    const count = this.draft().length;
    if (count > MAX_MESSAGE_CHARS) {
      return this.translator.t('conv.composer.tooLong', { max: MAX_MESSAGE_CHARS });
    }
    return count >= COUNTER_FROM ? this.translator.t('conv.composer.counter', { count, max: MAX_MESSAGE_CHARS }) : '';
  });

  /** Puts the caret in the field; `atEnd` also moves it after the last character, as after a written request. */
  focus(atEnd = false): void {
    const element = this.field().nativeElement;
    if (atEnd) {
      element.value = this.draft();
    }
    element.focus();
    if (atEnd) {
      element.setSelectionRange(element.value.length, element.value.length);
    }
  }

  /** Takes the caret out of the field, which closes a phone's on-screen keyboard. */
  release(): void {
    this.field().nativeElement.blur();
  }

  protected typed(event: Event): void {
    this.draftChange.emit((event.target as HTMLTextAreaElement).value);
  }

  protected submit(): void {
    if (this.canSend()) {
      this.send.emit();
    }
  }

  protected key(event: KeyboardEvent): void {
    if (event.isComposing) {
      return;
    }
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      this.submit();
    } else if (event.key === 'ArrowUp' && !event.shiftKey && !event.altKey && !event.ctrlKey && !event.metaKey) {
      if (this.draft() === '') {
        this.editLast.emit(event);
      }
    }
  }
}
