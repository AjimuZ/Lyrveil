// What a character written from the card of another application gets after its save (ADR 0119): the scenario and the
// lore that the user chose to keep, and what became of each, for the page of the character to say.
import { Injectable, inject, signal } from '@angular/core';
import { Observable, firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { ApiError, toApiError } from '../../core/api/api-error';
import { withNames } from '../../core/text/placeholders';
import { Character } from '../chats/chats.model';
import { SCENARIO_LIMITS } from '../scenarios/scenario.model';
import { AiCardOrigin, offersLore } from './ai-card.model';
import { DraftOpening } from './card.model';

/** The answer of `POST /characters/{id}/lore/import`, without the book: what became of the entries of the card. */
export interface CardLore {
  readonly report: { readonly entries: number; readonly disabled: number; readonly left_out: number };
}

/** One thing to keep. `T` is what the server answered of it. */
export type Extra<T> =
  | { readonly state: 'running' }
  | { readonly state: 'saved'; readonly result: T }
  | { readonly state: 'failed'; readonly failure: ApiError };

/** What `character`, written from the card of `origin`, was to get; null for what it was not. */
export interface AiCardKept {
  readonly character: Character;
  readonly origin: AiCardOrigin;
  readonly scenario: Extra<unknown> | null;
  readonly lore: Extra<CardLore> | null;
}

/**
 * Saves the extras of the character that was saved last. The character is there already, so nothing here can lose it, and
 * each extra stands on its own. The server judges the whole card again before it takes the lore, which can take many
 * seconds: the work goes on when the user leaves the page, and `current` still tells it when the user comes back.
 */
@Injectable({ providedIn: 'root' })
export class AiCardExtras {
  private readonly api = inject(ApiClient);
  private readonly kept = signal<AiCardKept | null>(null);

  readonly current = this.kept.asReadonly();

  /**
   * Saves what the user chose to keep of `origin` with `character`, which was just created from that card. Both extras
   * go by the name that was saved, not by the one that the model wrote.
   */
  async keep(character: Character, origin: AiCardOrigin): Promise<void> {
    const scenario = origin.saveOpening && origin.opening !== null;
    const lore = origin.addLore && offersLore(origin, character.first_name);
    if (scenario || lore) {
      await this.run({
        character,
        origin,
        scenario: scenario ? { state: 'running' } : null,
        lore: lore ? { state: 'running' } : null,
      });
    }
  }

  /** Tries again what failed, once nothing runs. */
  async retry(): Promise<void> {
    const kept = this.kept();
    if (kept !== null && !isRunning(kept)) {
      await this.run({ ...kept, scenario: again(kept.scenario), lore: again(kept.lore) });
    }
  }

  /** Forgets what the page of the character `id` has said, unless something still runs. */
  forget(id: string): void {
    const kept = this.kept();
    if (kept?.character.id === id && !isRunning(kept)) {
      this.kept.set(null);
    }
  }

  private async run(kept: AiCardKept): Promise<void> {
    this.kept.set(kept);
    const { character, origin } = kept;
    if (kept.scenario?.state === 'running' && origin.opening !== null) {
      const opening = titled(origin.opening, character.first_name);
      const body = { ...opening, character_id: character.id, language: character.primary_language };
      this.tell(character.id, { scenario: await settled(this.api.post('/scenarios', body)) });
    }
    if (kept.lore?.state === 'running' && origin.file !== null) {
      const body = new FormData();
      body.append('file', origin.file, 'card');
      const path = `/characters/${encodeURIComponent(character.id)}/lore/import`;
      this.tell(character.id, { lore: await settled(this.api.post<CardLore>(path, body)) });
    }
  }

  /** Changes what is told of the character `id`. Another one can have been saved while the server worked. */
  private tell(id: string, change: Partial<Pick<AiCardKept, 'scenario' | 'lore'>>): void {
    this.kept.update((kept) => (kept?.character.id === id ? { ...kept, ...change } : kept));
  }
}

/** `opening` with the name `char` in its title. A chat puts the names into the other texts, but shows no title. */
function titled(opening: DraftOpening, char: string): DraftOpening {
  return { ...opening, title: withNames(opening.title, { char }).slice(0, SCENARIO_LIMITS.title) };
}

export function isRunning({ scenario, lore }: AiCardKept): boolean {
  return scenario?.state === 'running' || lore?.state === 'running';
}

function again<T>(extra: Extra<T> | null): Extra<T> | null {
  return extra?.state === 'failed' ? { state: 'running' } : extra;
}

async function settled<T>(answer: Observable<T>): Promise<Extra<T>> {
  try {
    return { state: 'saved', result: await firstValueFrom(answer) };
  } catch (failure) {
    return { state: 'failed', failure: toApiError(failure) };
  }
}
