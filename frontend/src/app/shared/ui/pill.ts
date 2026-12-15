// ob-pill: a short status or kind label, as the global `.ob-pill` class draws it.
import { ChangeDetectionStrategy, Component, booleanAttribute, computed, input } from '@angular/core';

export type PillTone = 'neutral' | 'green' | 'violet' | 'lavender' | 'danger';

/**
 * The projected text is the label ("Pronto", "Promessa"): the tone only repeats what the word says, never replaces
 * it. Every tone keeps its text at 4.5:1 or more on its fill over `--ob-bg` or `--ob-surface` (danger is the lowest,
 * 4.89:1 on `--ob-surface`). The look lives in styles/components/_surfaces.scss,
 * shared with screens that write `<span class="ob-pill">` directly.
 */
@Component({
  selector: 'ob-pill',
  template: `<ng-content />`,
  host: { '[class]': 'classes()' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ObPill {
  readonly tone = input<PillTone>('neutral');
  readonly small = input(false, { transform: booleanAttribute });

  protected readonly classes = computed(
    () => `ob-pill ob-pill--${this.tone()}${this.small() ? ' ob-pill--sm' : ''}`,
  );
}
