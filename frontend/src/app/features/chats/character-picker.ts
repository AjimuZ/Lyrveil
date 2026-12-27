// The choice of the characters that join another one in a chat.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
  inject,
  input,
  model,
  signal,
  viewChild,
  viewChildren,
} from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey } from '../../core/i18n/translator';
import { fold } from '../../core/text/fold';
import { ObAvatar } from '../../shared/ui/avatar';
import { ObIcon } from '../../shared/ui/icon';
import { Character } from './chats.model';

/** From how many characters on the list has a search: up to here most of it is seen without scrolling. */
const SEARCH_FROM = 7;

/** One character of the list, and why it cannot be chosen. */
interface Row {
  readonly character: Character;
  readonly chosen: boolean;
  /** Somebody else in the chat has the same first name, which a group refuses (ADR 0090). */
  readonly sameName: boolean;
  readonly disabled: boolean;
}

/**
 * One checkbox for each of `characters`, with its picture, its name and its job, under the title `label` and over the
 * line `hint`. `value` holds the ids in the order they were chosen, which is their order in the group; `[(value)]`
 * binds a signal. Nothing is saved here.
 *
 * At most `room` of them can be chosen. A character is not offered either while its first name, without case and
 * accents, is one of `taken` or that of another chosen one, and its row says so. One that is chosen already stays
 * enabled, so that it can always be taken away. The server has the last word on both rules.
 *
 * A long list scrolls inside the control and has a search by name and job. The chosen ones, which the search and the
 * scrolling can hide, are then repeated under it, each with a button that takes it away. They are not over the list,
 * where a new one would move the rows under the finger. `idPrefix` starts the ids of the elements, so that two pickers
 * on one page stay apart.
 */
@Component({
  selector: 'lyr-character-picker',
  imports: [TranslatePipe, ObAvatar, ObIcon],
  templateUrl: './character-picker.html',
  styleUrl: './character-picker.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CharacterPicker {
  private readonly injector = inject(Injector);
  private readonly searchField = viewChild<ElementRef<HTMLInputElement>>('searchField');
  private readonly removeButtons = viewChildren<ElementRef<HTMLButtonElement>>('removeButton');

  readonly value = model.required<readonly string[]>();
  readonly characters = input.required<readonly Character[]>();
  readonly room = input.required<number>();
  readonly taken = input.required<readonly string[]>();
  readonly label = input.required<TextKey>();
  readonly hint = input.required<TextKey>();
  readonly idPrefix = input.required<string>();

  protected readonly query = signal('');
  protected readonly searchable = computed(() => this.characters().length >= SEARCH_FROM);

  /** The chosen characters in the order of `value`. */
  protected readonly chosen = computed(() =>
    this.value().flatMap((id) => this.characters().filter((character) => character.id === id)),
  );
  protected readonly full = computed(() => this.value().length >= this.room());

  protected readonly rows = computed<readonly Row[]>(() => {
    const query = this.searchable() ? fold(this.query()) : '';
    const taken = this.taken().map(fold);
    return this.characters()
      .filter(({ full_name: name, occupation }) => fold(`${name} ${occupation ?? ''}`).includes(query))
      .map((character) => {
        const name = fold(character.first_name);
        const chosen = this.value().includes(character.id);
        const sameName =
          taken.includes(name) ||
          this.chosen().some((other) => other.id !== character.id && fold(other.first_name) === name);
        return { character, chosen, sameName, disabled: !chosen && (sameName || this.full()) };
      });
  });

  /** What the list alone does not explain: a search without results, or why nobody else can be chosen. */
  protected readonly note = computed<TextKey | null>(() => {
    if (this.rows().length === 0) {
      return 'characters.empty.search';
    }
    return this.full() ? 'characterPicker.full' : null;
  });

  protected toggle(id: string): void {
    this.value.update((ids) => (ids.includes(id) ? ids.filter((other) => other !== id) : [...ids, id]));
  }

  /** Takes a chosen character away. The focus goes to the next one, else to the search, because its button is gone. */
  protected remove(id: string): void {
    const place = this.value().indexOf(id);
    this.toggle(id);
    afterNextRender(
      () => {
        const buttons = this.removeButtons();
        const next = buttons.at(Math.min(place, buttons.length - 1)) ?? this.searchField();
        next?.nativeElement.focus();
      },
      { injector: this.injector },
    );
  }

  protected search(event: Event): void {
    this.query.set((event.target as HTMLInputElement).value);
  }

  /** Esc clears a search that holds text; without text it is left to the dialog around the picker, which closes. */
  protected clearSearch(event: Event): void {
    if (this.query() !== '') {
      event.preventDefault();
      this.query.set('');
    }
  }
}
