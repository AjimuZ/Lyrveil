// The choice of several worlds at once, for a chat or a scenario that is being created.
import { ChangeDetectionStrategy, Component, input, model } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey } from '../../core/i18n/translator';
import { LoreBook } from './lore.model';

/**
 * One chip for each of `worlds`, pressed while its world is chosen, with the title **Mondi** and the line `hint`, which
 * says where the chosen worlds are read. `value` holds the ids in the order they were chosen; `[(value)]` binds a
 * signal. Nothing is linked here: whoever creates the chat or the scenario sends the ids with it. Many worlds scroll
 * inside the control. `idPrefix` starts the ids of the title and of the line, so two pickers on one page stay apart.
 */
@Component({
  selector: 'lyr-world-picker',
  imports: [TranslatePipe],
  templateUrl: './world-picker.html',
  styleUrl: './world-picker.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class WorldPicker {
  readonly value = model.required<readonly string[]>();
  readonly worlds = input.required<readonly LoreBook[]>();
  readonly hint = input.required<TextKey>();
  readonly idPrefix = input.required<string>();

  protected toggle(id: string): void {
    this.value.update((chosen) => (chosen.includes(id) ? chosen.filter((other) => other !== id) : [...chosen, id]));
  }
}
