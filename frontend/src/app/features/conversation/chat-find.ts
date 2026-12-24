// Find bar of a conversation (Ctrl+F): a field, the position among the matches, and previous, next and close buttons.
import { ChangeDetectionStrategy, Component, ElementRef, computed, inject, input, output, viewChild } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { ObIcon } from '../../shared/ui/icon';

/**
 * The bar is purely presentational: `ChatFindStore` owns the query and the matches. `position` is the 1-based place of
 * the current match, 0 when there is none. Enter goes to the next match and Shift+Enter to the previous one; Esc
 * closes the bar. The count is a polite live region, so every step is read out as "2 di 5"; until the answer is here it
 * says so, and never "no results" for a search that has not ended or has failed.
 *
 * It looks like the prototype's find bar: under the header on wide layouts; under 640 px the header's bar steps aside
 * (`lyr-conversation-header`, `finding`) and **Chiudi la ricerca** becomes a back arrow at the start, as in WhatsApp.
 */
@Component({
  selector: 'lyr-chat-find',
  imports: [TranslatePipe, ObIcon],
  template: `
    <div class="find" role="search" [attr.aria-label]="'conv.find.label' | t">
      <div class="ob-searchbox box">
        <ob-icon class="ob-searchbox__icon" name="search" [size]="18" />
        <input
          #field
          id="chat-find-field"
          class="ob-searchbox__input"
          type="search"
          autocomplete="off"
          spellcheck="false"
          enterkeyhint="search"
          maxlength="200"
          [attr.aria-label]="'conv.find.label' | t"
          [placeholder]="'conv.find.placeholder' | t"
          [value]="query()"
          (input)="queryChange.emit($any($event.target).value)"
          (keydown.enter)="$event.preventDefault(); step.emit(1)"
          (keydown.shift.enter)="$event.preventDefault(); step.emit(-1)"
          (keydown.escape)="$event.stopPropagation(); closed.emit()"
        />
      </div>
      <span class="count" role="status" data-testid="find-count">{{ countText() }}</span>
      <button type="button" class="ob-icon-btn ob-icon-btn--ghost ob-icon-btn--md" [attr.aria-label]="'conv.find.previous' | t" [disabled]="count() === 0" (click)="step.emit(-1)">
        <ob-icon name="chevron-up" />
      </button>
      <button type="button" class="ob-icon-btn ob-icon-btn--ghost ob-icon-btn--md" [attr.aria-label]="'conv.find.next' | t" [disabled]="count() === 0" (click)="step.emit(1)">
        <ob-icon name="chevron-down" />
      </button>
      <button type="button" class="ob-icon-btn ob-icon-btn--ghost ob-icon-btn--md close" [attr.aria-label]="'conv.find.close' | t" (click)="closed.emit()">
        <ob-icon class="x" name="x" />
        <ob-icon class="back" name="arrow-left" />
      </button>
    </div>
  `,
  styleUrl: './chat-find.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ChatFind {
  private readonly translator = inject(Translator);
  private readonly field = viewChild.required<ElementRef<HTMLInputElement>>('field');

  readonly query = input.required<string>();
  /** How many messages match. */
  readonly count = input.required<number>();
  /** The 1-based place of the current match, or 0. */
  readonly position = input.required<number>();
  /** The answer, or the history that holds the current match, is on its way. */
  readonly busy = input.required<boolean>();
  /** The last search failed; Enter searches again. */
  readonly failed = input.required<boolean>();

  readonly queryChange = output<string>();
  readonly step = output<-1 | 1>();
  readonly closed = output();

  protected readonly countText = computed(() => {
    if (this.query().trim() === '') {
      return '';
    }
    if (this.busy()) {
      return this.translator.t('conv.find.searching');
    }
    if (this.failed()) {
      return this.translator.t('conv.find.failed');
    }
    return this.count() === 0
      ? this.translator.t('conv.find.none')
      : this.translator.t('conv.find.count', { index: this.position(), total: this.count() });
  });

  /** Puts the caret in the field with its text selected, ready to be replaced. */
  focus(): void {
    const element = this.field().nativeElement;
    element.focus();
    element.select();
  }
}
