// Screen 7 of docs/frontend.md: the scenario list with search, an archived tab, the edit form, and the start of a chat.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  OnInit,
  WritableSignal,
  afterNextRender,
  computed,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Announcer } from '../../core/shell/announcer';
import { StoriesSwitch } from '../../core/shell/stories-switch';
import { warnBeforeUnload } from '../../core/shell/unload-warning';
import { withNames } from '../../core/text/placeholders';
import { ObAvatar } from '../../shared/ui/avatar';
import { ObEmptyState } from '../../shared/ui/empty-state';
import { ObIcon } from '../../shared/ui/icon';
import { ObSkeleton } from '../../shared/ui/skeleton';
import { TextKey, Translator } from '../../core/i18n/translator';
import { HasUnsavedChanges } from '../characters/leave-guard';
import { Character, LANGUAGE_CODES } from '../chats/chats.model';
import { LoreLinks } from '../lore/lore-links';
import { LoreBook, ScenarioProposal, StoryProposal } from '../lore/lore.model';
import { StoryWriter } from '../lore/story-writer';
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

/** A text of the form, by its name in the API. */
interface TextField {
  readonly name: keyof ScenarioProposal['fields'];
  readonly label: TextKey;
  readonly value: WritableSignal<string>;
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
 * restore, and delete with an inline confirmation. It shows the names in place of `{{char}}` and `{{user}}`, which the
 * form keeps. The form (title, description, setting, opening message, optional
 * character, persona, language) creates a scenario or replaces the fields of the one being edited; a refusal of the
 * server stays on screen with its reason. The form offers the active personas, and a scenario that names an archived
 * one keeps it until another is chosen. A note says that conversations already started keep their own copy. A new
 * scenario is created with the active worlds pressed in **Mondi**; the ones of an existing scenario are listed under
 * the form, with the controls to link and unlink one, which act at once. The h1 is **Scenari** at every width; on
 * phones `lyr-stories-switch` sits under it and leads to the worlds, and **Nuovo scenario** is a floating button, away
 * while the form is open.
 *
 * The form can ask the text model for its blank texts (ADR 0118). The answer goes only in the fields that are still
 * blank when it arrives, and a line names them. Until the save, leaving the form asks first.
 */
@Component({
  selector: 'lyr-scenarios-screen',
  imports: [RouterLink, TranslatePipe, StoriesSwitch, ObAvatar, ObEmptyState, ObIcon, ObSkeleton, StoryWriter, WorldLinks, WorldPicker],
  templateUrl: './scenarios-screen.html',
  styleUrl: './scenarios-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ScenariosScreen implements OnInit, HasUnsavedChanges {
  protected readonly store = inject(ScenariosStore);
  private readonly personaStore = inject(PersonasStore);
  private readonly loreLinks = inject(LoreLinks);
  private readonly translator = inject(Translator);
  private readonly announcer = inject(Announcer);
  private readonly injector = inject(Injector);
  private readonly formTitle = viewChild<ElementRef<HTMLElement>>('formTitle');
  private readonly writtenLine = viewChild<ElementRef<HTMLElement>>('writtenLine');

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

  private readonly texts: readonly TextField[] = [
    { name: 'title', label: 'scenarios.title', value: this.title },
    { name: 'description', label: 'scenarios.description', value: this.description },
    { name: 'setting', label: 'scenarios.setting', value: this.setting },
    { name: 'opening_message', label: 'scenarios.opening', value: this.openingMessage },
  ];
  private readonly blankTexts = computed(() => this.texts.filter(({ value }) => value().trim() === ''));
  /** What the user asked the text model. */
  protected readonly request = signal('');
  /** The names of the fields that the text model wrote last. Empty when the form holds nothing unsaved of it. */
  protected readonly written = signal<readonly TextKey[]>([]);
  protected readonly writtenText = computed(() =>
    this.translator.t('story.scenario.ready', {
      fields: this.written()
        .map((label) => this.translator.t(label))
        .join(', '),
    }),
  );
  /** Whether no field is left for the text model. */
  protected readonly full = computed(() => this.blankTexts().length === 0);
  /** The text model needs a blank field, and something to start from: a description or a field with a text. */
  protected readonly askable = computed(
    () => !this.full() && (this.request().trim() !== '' || this.blankTexts().length < this.texts.length),
  );
  protected readonly draftDetails = computed(() => ({
    character_id: this.characterId() || null,
    current: Object.fromEntries(this.texts.map(({ name, value }) => [name, value()])),
  }));
  /** The language of the texts: the scenario's, else the one its character writes in, else null. */
  protected readonly draftLanguage = computed(
    () =>
      this.language() ||
      this.characters().find((character) => character.id === this.characterId())?.primary_language ||
      null,
  );

  protected readonly titleValid = computed(() => {
    const length = this.title().trim().length;
    return length >= 1 && length <= SCENARIO_LIMITS.title;
  });

  constructor() {
    warnBeforeUnload(
      computed(() => this.hasUnsavedChanges()),
      this.injector,
    );
  }

  /** Whether texts of the text model would be lost. */
  hasUnsavedChanges(): boolean {
    return this.written().length > 0;
  }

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
    // What is in an open form of a new scenario stays.
    if (this.editing() !== 'new') {
      if (!this.mayLeaveForm()) {
        return;
      }
      this.fill(null);
      this.editing.set('new');
    }
    this.afterRender(() => this.formTitle()?.nativeElement.focus());
  }

  protected edit(scenario: Scenario): void {
    if (this.mayLeaveForm()) {
      this.fill(scenario);
      this.editing.set(scenario.id);
    }
  }

  protected cancel(): void {
    if (this.mayLeaveForm()) {
      this.closeForm();
      this.store.clearActionError();
    }
  }

  /** Puts the texts of the text model in the fields that are still blank. */
  protected show(proposal: StoryProposal): void {
    if (proposal.task !== 'scenario') {
      return;
    }
    const filled = this.blankTexts().filter(({ name }) => proposal.fields[name] !== undefined);
    for (const { name, value } of filled) {
      value.set(proposal.fields[name] ?? '');
    }
    if (filled.length === 0) {
      return;
    }
    this.written.set(filled.map(({ label }) => label));
    this.announcer.announce(this.writtenText());
    this.afterRender(() => {
      if (document.activeElement === null || document.activeElement === document.body) {
        this.writtenLine()?.nativeElement.focus();
      }
    });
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
        this.closeForm();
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
      this.closeForm();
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

  /** `text` of the scenario with the names that a chat of it puts into its placeholders. */
  protected named(scenario: Scenario, text: string): string {
    const personas = this.personas();
    const persona = personas.find((item) => item.id === scenario.persona_id) ?? personas[0];
    return withNames(text, {
      char: this.characterOf(scenario)?.first_name ?? this.translator.t('scenarios.anyCharacter'),
      user: persona?.name ?? this.translator.t('conv.you'),
    });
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
    this.request.set('');
    this.written.set([]);
  }

  private closeForm(): void {
    this.editing.set(null);
    this.written.set([]);
  }

  private mayLeaveForm(): boolean {
    return !this.hasUnsavedChanges() || window.confirm(this.translator.t('creator.leave'));
  }

  private afterRender(work: () => void): void {
    afterNextRender(work, { injector: this.injector });
  }
}
