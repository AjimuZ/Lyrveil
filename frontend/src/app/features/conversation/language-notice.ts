// lyr-language-notice: tells that the user writes in another language than the chat's, and offers to change it.
import { ChangeDetectionStrategy, Component, computed, inject, linkedSignal, output, signal } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { Announcer } from '../../core/shell/announcer';
import { ConversationStore } from './conversation-store';
import { loadDismissedLanguage, saveDismissedLanguage } from './language-notice-storage';

/** Returns the name of the language `code` in `locale`, or the code itself when the browser does not know it. */
export function languageName(code: string, locale: string): string {
  try {
    return new Intl.DisplayNames([locale], { type: 'language' }).of(code) ?? code;
  } catch {
    return code;
  }
}

/**
 * One quiet line above the messages while the server reads the user's newest messages in another language than the
 * chat's (`written_language`, ADR 0099). The chat's language decides the reply checks, the memories and the summaries,
 * so a wrong one spoils them. The language never changes alone: the first button sets it with `PATCH`, and **Lascia
 * così** hides the notice of that language for this chat on this browser.
 *
 * `closed` tells the screen that the line went away under the user's focus. A refused change keeps the line and shows in
 * the screen's error banner.
 */
@Component({
  selector: 'lyr-language-notice',
  imports: [TranslatePipe],
  template: `
    @if (written(); as code) {
      <section class="notice" [attr.aria-label]="'conv.details.language' | t" data-testid="language-notice">
        <p role="status">{{ 'conv.language.notice' | t: { written: nameOf(code), chat: nameOf(chatLanguage()) } }}</p>
        <button type="button" class="ob-btn ob-btn--secondary ob-btn--sm" [disabled]="saving()" (click)="accept(code)">
          {{ 'conv.language.set' | t: { language: nameOf(code) } }}
        </button>
        <button type="button" class="ob-btn ob-btn--ghost ob-btn--sm" [disabled]="saving()" (click)="dismiss(code)">
          {{ 'conv.language.keep' | t }}
        </button>
      </section>
    }
  `,
  styleUrl: './language-notice.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class LanguageNotice {
  readonly closed = output();

  private readonly store = inject(ConversationStore);
  private readonly translator = inject(Translator);
  private readonly announcer = inject(Announcer);

  protected readonly saving = signal(false);
  private readonly chatId = computed(() => this.store.conversation()?.id ?? null);
  private readonly dismissed = linkedSignal<string | null, string | null>({
    source: this.chatId,
    computation: (id) => (id === null ? null : loadDismissedLanguage(id)),
  });
  protected readonly chatLanguage = computed(() => this.store.conversation()?.effective_language ?? '');
  /** The language to offer: the one the user writes, when it is not the chat's and was not dismissed here. */
  protected readonly written = computed(() => {
    const written = this.store.conversation()?.written_language ?? null;
    const own = this.chatLanguage().split(/[-_]/, 1)[0]?.toLowerCase();
    return written === null || written === own || written === this.dismissed() ? null : written;
  });

  protected nameOf(code: string): string {
    return languageName(code, this.translator.locale());
  }

  protected async accept(code: string): Promise<void> {
    this.saving.set(true);
    const changed = await this.store.setLanguage(code);
    this.saving.set(false);
    if (changed) {
      this.announcer.announce(this.translator.t('conv.language.changed', { language: this.nameOf(code) }));
      this.closed.emit();
    }
  }

  protected dismiss(code: string): void {
    const id = this.chatId();
    if (id !== null) {
      saveDismissedLanguage(id, code);
    }
    this.dismissed.set(code);
    this.closed.emit();
  }
}
