// lyr-brand-mark: the Lyrveil butterfly, drawn inline so its wings take the brand gradient from the tokens.
import { ChangeDetectionStrategy, Component } from '@angular/core';

import { randomId } from '../random-id';

/**
 * The butterfly of the prototype: two gradient wings per side, mirrored, with a lilac rim and two tail drops. It is
 * decorative (`aria-hidden`), because the word "Lyrveil" or an accessible name always stands beside it. The size comes
 * from the host's `--brand-size` (28 px by default); the view box is 40 x 36. The gradient stops take `--ob-brand-*`
 * through the stylesheet, never a color in the template (tools/check-styles.mjs), and each instance has its own
 * gradient ids, so two marks on one page never share or lose a gradient.
 */
@Component({
  selector: 'lyr-brand-mark',
  templateUrl: './brand-mark.html',
  styleUrl: './brand-mark.scss',
  host: { 'aria-hidden': 'true' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class BrandMark {
  private readonly id = `brand-${randomId()}`;
  protected readonly top = `${this.id}-top`;
  protected readonly low = `${this.id}-low`;
  protected readonly topFill = `url(#${this.top})`;
  protected readonly lowFill = `url(#${this.low})`;
}
