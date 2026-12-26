// Screen 7 of docs/frontend.md: the scenario list with search, an archived tab, the edit form, and the start of a chat.
import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Announcer } from '../../core/shell/announcer';
import { StoriesSwitch } from '../../core/shell/stories-switch';
import { ObAvatar } from '../../shared/ui/avatar';
import { ObEmptyState } from '../../shared/ui/empty-state';
import { ObIcon } from '../../shared/ui/icon';
import { ObSkeleton } from '../../shared/ui/skeleton';
import { TextKey, Translator } from '../../core/i18n/translator';
import { Character, LANGUAGE_CODES } from '../chats/chats.model';
import { LoreLinks } from '../lore/lore-links';
import { LoreBook } from '../lore/lore.model';
import { WorldLinks } from '../lore/world-links';
import { WorldPicker } from '../lore/world-picker';
import { Persona } from '../personas/persona.model';
import { PersonasStore } from '../personas/personas-store';
import { SCENARIO_LIMITS, Scenario, ScenarioStatus } from './scenario.model';
import { ScenariosStore } from './scenarios-store';

interface Tab {
  readonly status: ScenarioStatus;
  readonly label: TextKey;
}

const LANGUAGE_LABELS = {
  it: 'language.it',
  en: 'language.en',
  fr: 'language.fr',
  de: 'language.de',
  es: 'language.es',
} as const satisfies Record<(typeof LANGUAGE_CODES)[number], TextKey>;

/**
 * The scenarios, as cards in a grid (ADR 0057). A card shows the character's avatar (or a neutral tile for "any"), the
 * title, the character and language, the setting and the description, and has **Inizia conversazione** (a link to the
 * chat list that opens the new-chat picker with this scenario chosen), edit, a copy that keeps its worlds, archive or
 * restore, and delete with an inline confirmation. The form (title, description, setting, opening message, optional
 * character, persona, language) creates a scenario or replaces the fields of the one being edited; a refusal of the
 * server stays on screen with its reason. The form offers the active personas, and a scenario that names an archived
 * one keeps it until another is chosen. A note says that conversations already started keep their own copy. A new
 * scenario is created with the active worlds pressed in **Mondi**; the ones of an existing scenario are listed under
 * the form, with the controls to link and unlink one, which act at once. The h1 is **Scenari** at every width; on
 * phones `lyr-stories-switch` sits under it and leads to the worlds, and **Nuovo scenario** is a floating button.
 */
@Component({
  selector: 'lyr-scenarios-screen',
  imports: [RouterLink, TranslatePipe, StoriesSwitch, ObAvatar, ObEmptyState, ObIcon, ObSkeleton, WorldLinks, WorldPicker],
  templateUrl: './scenarios-screen.html',
  styleUrl: './scenarios-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ScenariosScreen implements OnInit {
  protected readonly store = inject(ScenariosStore);
  private readonly personaStore = inject(PersonasStore);
  private readonly loreLinks = inject(LoreLinks);
  private readonly translator = inject(Translator);
  private readonly announcer = inject(Announcer);

  protected readonly tabs: readonly Tab[] = [
    { status: 'active', label: 'scenarios.tab.active' },
    { status: 'archived', label: 'scenarios.tab.archived' },
  ];
  protected readonly languages = LANGUAGE_CODES.map((value) => ({ value, label: LANGUAGE_LABELS[value] }));
  protected readonly limits = SCENARIO_LIMITS;

  protected readonly characters = signal<readonly Character[]>([]);
  /** The active personas, the default first. Empty while unread: the form then sends back the persona it was given. */
  protected readonly personas = signal<readonly Persona[]>([]);
  /** The active worlds, by name. Empty while unread or when they cannot be read: the form then offers none. */
  protected readonly worlds = signal<readonly LoreBook[]>([]);
  /** Whether the form is open: `'new'`, the id of the scenario being edited, or null. */
  protected readonly editing = signal<string | null>(null);
  /** The id of the scenario whose delete is waiting for a confirmation, or null. */
  protected readonly confirmingDelete = signal<string | null>(null);
  protected readonly busy = signal(false);
  /** Whether a copy is being made. */
  protected readonly duplicating = signal(false);
  protected readonly attempted = signal(false);

  protected readonly title = signal('');
  protected readonly description = signal('');
  protected readonly setting = signal('');
  protected readonly openingMessage = signal('');
  protected readonly characterId = signal('');
  protected readonly personaId = signal('');
  protected readonly language = signal('');
  /** The worlds chosen for a new scenario. */
  protected readonly worldIds = signal<readonly string[]>([]);
  /** The persona of the scenario being edited, or an empty string. */
  private readonly storedPersonaId = signal('');
  /** That persona when it is no longer active, so that the form can show it and a save does not lose it. */
  protected readonly archivedPersonaId = computed(() => {
    const stored = this.storedPersonaId();
    return this.personas().some((persona) => persona.id === stored) ? '' : stored;
  });

  protected readonly titleValid = computed(() => {
    const length = this.title().trim().length;
    return length >= 1 && length <= SCENARIO_LIMITS.title;
  });

  ngOnInit(): void {
    this.store.clearActionError();
    void this.store.showTab(this.store.tab());
    void this.store.listCharacters().then(
      (found) => this.characters.set(found),
      () => this.characters.set([]),
    );
    void this.personaStore.listActive().then(
      (found) => this.personas.set(found),
      () => this.personas.set([]),
    );
    void this.loreLinks.activeWorlds().then(
      (found) => this.worlds.set(found),
      () => this.worlds.set([]),
    );
  }

  protected newScenario(): void {
    this.fill(null);
    this.editing.set('new');
  }

  protected edit(scenario: Scenario): void {
    this.fill(scenario);
    this.editing.set(scenario.id);
  }

  protected cancel(): void {
    this.editing.set(null);
    this.store.clearActionError();
  }

  protected async submit(event: Event): Promise<void> {
    event.preventDefault();
    this.attempted.set(true);
    const target = this.editing();
    if (target === null || !this.titleValid() || this.busy()) {
      return;
    }
    this.busy.set(true);
    try {
      const fields = {
        title: this.title().trim(),
        description: this.description().trim(),
        setting: this.setting().trim(),
        opening_message: this.openingMessage().trim(),
        character_id: this.characterId() || null,
        language: this.language() || null,
        persona_id: this.personaId() || null,
      };
      const saved = await this.store.save(target === 'new' ? null : target, fields, this.worldIds());
      if (saved !== null) {
        this.editing.set(null);
      }
    } finally {
      this.busy.set(false);
    }
  }

  /** **Duplica**: copies the scenario, once at a time, and announces the title of the copy, now first in the list. */
  protected async duplicate(scenario: Scenario): Promise<void> {
    if (this.duplicating()) {
      return;
    }
    this.confirmingDelete.set(null);
    this.duplicating.set(true);
    try {
      const copy = await this.store.duplicate(scenario);
      if (copy !== null) {
        this.announcer.announce(this.translator.t('scenarios.duplicated', { title: copy.title }));
      }
    } finally {
      this.duplicating.set(false);
    }
  }

  protected async toggleArchive(scenario: Scenario): Promise<void> {
    this.confirmingDelete.set(null);
    await this.store.toggleArchive(scenario);
  }

  protected async confirmRemove(scenario: Scenario): Promise<void> {
    this.confirmingDelete.set(null);
    const removed = await this.store.remove(scenario);
    if (removed && this.editing() === scenario.id) {
      this.editing.set(null);
    }
  }

  protected search(event: Event): void {
    this.store.search((event.target as HTMLInputElement).value);
  }

  protected characterName(scenario: Scenario): string | null {
    return this.characterOf(scenario)?.full_name ?? null;
  }

  /** The character the scenario is for, when it still exists in the loaded list. */
  protected characterOf(scenario: Scenario): Character | undefined {
    return this.characters().find((character) => character.id === scenario.character_id);
  }

  /** Returns the catalog key of the scenario's language name, or null when it inherits or the code is unknown. */
  protected languageKey(scenario: Scenario): TextKey | null {
    const known = LANGUAGE_CODES.find((code) => code === scenario.language);
    return known === undefined ? null : LANGUAGE_LABELS[known];
  }

  protected valueOf(event: Event): string {
    return (event.target as HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement).value;
  }

  private fill(scenario: Scenario | null): void {
    this.store.clearActionError();
    this.attempted.set(false);
    this.title.set(scenario?.title ?? '');
    this.description.set(scenario?.description ?? '');
    this.setting.set(scenario?.setting ?? '');
    this.openingMessage.set(scenario?.opening_message ?? '');
    this.characterId.set(scenario?.character_id ?? '');
    this.personaId.set(scenario?.persona_id ?? '');
    this.storedPersonaId.set(scenario?.persona_id ?? '');
    this.language.set(scenario?.language ?? '');
    this.worldIds.set([]);
  }
}
