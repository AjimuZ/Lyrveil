// lyr-ai-card-saved: what became of the scenario and the lore of a character written from the card of another application,
// on the page of that character after its save (ADR 0119).
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  computed,
  inject,
  input,
  viewChild,
} from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { AiCardExtras, CardLore, isRunning } from './ai-card-extras';

/** Follows `AiCardExtras` for one character and shows nothing for the others. What it said is forgotten with the page. */
@Component({
  selector: 'lyr-ai-card-saved',
  imports: [RouterLink, TranslatePipe],
  templateUrl: './ai-card-saved.html',
  styleUrl: './ai-card-outcome.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AiCardSaved {
  private readonly translator = inject(Translator);
  private readonly extras = inject(AiCardExtras);
  private readonly notice = viewChild<ElementRef<HTMLElement>>('notice');

  readonly characterId = input.required<string>();

  protected readonly kept = computed(() => {
    const kept = this.extras.current();
    return kept?.character.id === this.characterId() ? kept : null;
  });
  protected readonly canRetry = computed(() => {
    const kept = this.kept();
    return kept !== null && !isRunning(kept) && [kept.scenario, kept.lore].some((extra) => extra?.state === 'failed');
  });

  constructor() {
    inject(DestroyRef).onDestroy(() => this.extras.forget(this.characterId()));
  }

  protected added({ report }: CardLore): string {
    const added = this.translator.plural('aiCard.saved.lore', report.entries);
    return report.disabled === 0 ? added : `${added} ${this.translator.plural('aiCard.saved.lore.off', report.disabled)}`;
  }

  protected reasonOf(failure: ApiError): string {
    return failure.detail ?? this.translator.t(failure.textKey);
  }

  /** The button goes while the work runs, so the focus moves to the notice, which tells how it ends. */
  protected retry(): void {
    this.notice()?.nativeElement.focus();
    void this.extras.retry();
  }
}
