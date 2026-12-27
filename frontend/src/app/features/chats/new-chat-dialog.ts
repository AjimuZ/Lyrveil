// Dialog that starts a chat: pick a character and a language, or fill the minimal character form first.
import { ChangeDetectionStrategy, Component, ElementRef, computed, inject, signal, viewChild } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiError, toApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { LoreLinks } from '../lore/lore-links';
import { LoreBook, LoreLink } from '../lore/lore.model';
import { WorldPicker } from '../lore/world-picker';
import { PERSONA_LIMITS, Persona } from '../personas/persona.model';
import { PersonasStore } from '../personas/personas-store';
import { Scenario } from '../scenarios/scenario.model';
import { ScenariosStore } from '../scenarios/scenarios-store';
import { ObIcon } from '../../shared/ui/icon';
import { StyleChoice } from '../characters/style-choice';
import { CharacterPicker } from './character-picker';
import { ChatsStore } from './chats-store';
import { Character, GrammaticalGender, LANGUAGE_CODES, MAX_MEMBERS, RenderStyle } from './chats.model';

interface Option<T extends string> {
  readonly value: T;
  readonly label: TextKey;
}

export const GENDER_OPTIONS: readonly Option<GrammaticalGender>[] = [
  { value: 'non_indicato', label: 'character.gender.non_indicato' },
  { value: 'femminile', label: 'character.gender.femminile' },
  { value: 'maschile', label: 'character.gender.maschile' },
];

const LANGUAGE_LABELS = {
  it: 'language.it',
  en: 'language.en',
  fr: 'language.fr',
  de: 'language.de',
  es: 'language.es',
} as const satisfies Record<(typeof LANGUAGE_CODES)[number], TextKey>;

export const LANGUAGE_OPTIONS: readonly Option<string>[] = LANGUAGE_CODES.map((value) => ({
  value,
  label: LANGUAGE_LABELS[value],
}));

const MAX_NAME_LENGTH = 80;
const MIN_AGE = 18;
const MAX_AGE = 120;

type Step = 'pick' | 'create';

/** What the user came from: a scenario or a world whose card started the chat. */
interface Start {
  readonly scenarioId?: string | null;
  readonly worldId?: string | null;
}

/**
 * A modal `<dialog>`. `open()` shows it and loads the characters; the user picks one and starts the chat, or creates a
 * character with the minimal form (first name, optional last name, age, how it speaks of itself, language, the style of
 * its pictures), which then becomes the selected one. A link opens the full Creator (`/characters/new`) for everything
 * the minimal form leaves out; the form stays for the quick start. A start or a save that the server refuses
 * keeps the dialog open and shows the reason; success on a start closes it, and the new row appears in the list.
 *
 * The picker also asks **Persona** (active personas only, so an archived one is never offered) and **Cosa sa di te
 * all'inizio**. The persona is preselected: the scenario's, when the chosen scenario names an offered one, otherwise
 * the default; until the user picks one by hand, choosing another scenario moves it again. The chat's persona is fixed
 * at the start, which is why this is the only place that chooses it. **Memoria condivisa** is a switch, off each time
 * the dialog opens, that the chat's details can change later (ADR 0079).
 *
 * **Mondi** links worlds to this chat alone (ADR 0118), and is there once an active world exists. The worlds of the
 * character and of the scenario need no choice, and the details of the chat list them all. A chat started from a world
 * has it chosen, with a character linked to it; one started from a list filtered by a world has that world chosen.
 *
 * **Insieme a** makes a group of the chat with up to five more characters (ADR 0090, ADR 0120), and is there once two
 * characters exist. A line then says who will answer. **Scenario** offers those for any character and those for one of
 * the chosen ones, in any place of the group, and a chosen scenario leaves with its character. Two equal names are not
 * offered, and the server says why it refuses those that are chosen all the same.
 */
@Component({
  selector: 'lyr-new-chat-dialog',
  imports: [TranslatePipe, RouterLink, CharacterPicker, ObIcon, StyleChoice, WorldPicker],
  templateUrl: './new-chat-dialog.html',
  styleUrl: './new-chat-dialog.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class NewChatDialog {
  private readonly store = inject(ChatsStore);
  private readonly translator = inject(Translator);
  private readonly scenarioStore = inject(ScenariosStore);
  private readonly personaStore = inject(PersonasStore);
  private readonly loreLinks = inject(LoreLinks);
  private readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');

  protected readonly genders = GENDER_OPTIONS;
  protected readonly languages = LANGUAGE_OPTIONS;

  protected readonly step = signal<Step>('pick');
  protected readonly loading = signal(false);
  protected readonly busy = signal(false);
  protected readonly characters = signal<readonly Character[]>([]);
  protected readonly error = signal<ApiError | null>(null);

  protected readonly characterId = signal('');
  protected readonly language = signal('');
  /** Everybody but the first character, who can be with it in a group. */
  protected readonly others = computed(() => this.characters().filter(({ id }) => id !== this.characterId()));
  /** The other characters of a group, in the order of the choice; empty for a chat with one. */
  protected readonly otherIds = signal<readonly string[]>([]);
  protected readonly roomForOthers = MAX_MEMBERS - 1;
  /** The names that nobody else in a group can have: the first character's, and the user's, whole and first word. */
  protected readonly takenNames = computed(() => {
    const first = this.characters().find(({ id }) => id === this.characterId())?.first_name ?? '';
    const yours = this.personas().find(({ id }) => id === this.personaId())?.name.trim() ?? '';
    return [first, yours, yours.split(/\s+/)[0] ?? ''].filter((name) => name !== '');
  });
  /** Who answers a message in the group of this choice, by the server's own rule for its size (ADR 0120). */
  protected readonly whoAnswers = computed<TextKey | null>(() => {
    const others = this.otherIds().length;
    if (others === 0) {
      return null;
    }
    return others === 1 ? 'newChat.answers.both' : 'newChat.answers.two';
  });
  protected readonly scenarios = signal<readonly Scenario[]>([]);
  protected readonly scenarioId = signal('');
  /** The scenarios that this chat can start from: those for any character and those for one of the chosen ones. */
  protected readonly choices = computed(() => {
    const chosen = [this.characterId(), ...this.otherIds()];
    return this.scenarios().filter(({ character_id: only }) => only === null || chosen.includes(only));
  });

  /** The active worlds, by name. Empty when they could not be loaded: the chat then has only those it inherits. */
  protected readonly worlds = signal<readonly LoreBook[]>([]);
  protected readonly worldIds = signal<readonly string[]>([]);

  /** The active personas, the default first. Empty when they could not be loaded: the server then picks the default. */
  protected readonly personas = signal<readonly Persona[]>([]);
  protected readonly personaId = signal('');
  protected readonly personaNote = signal('');
  protected readonly noteLimit = PERSONA_LIMITS.note;
  protected readonly sharesMemory = signal(false);
  /** True once the user chose a persona by hand, so a later scenario choice no longer moves it. */
  private personaChosen = false;

  protected readonly firstName = signal('');
  protected readonly lastName = signal('');
  protected readonly age = signal('');
  protected readonly gender = signal<GrammaticalGender>('non_indicato');
  // A new character speaks the interface language until the user picks another (ADR 0065).
  protected readonly primaryLanguage = signal<string>(this.translator.language());
  protected readonly renderStyle = signal<RenderStyle>('anime');
  protected readonly attempted = signal(false);

  protected readonly firstNameValid = computed(() => {
    const length = this.firstName().trim().length;
    return length >= 1 && length <= MAX_NAME_LENGTH;
  });
  protected readonly lastNameValid = computed(() => this.lastName().trim().length <= MAX_NAME_LENGTH);
  protected readonly ageValid = computed(() => {
    const text = this.age().trim();
    const value = Number(text);
    return /^\d+$/.test(text) && value >= MIN_AGE && value <= MAX_AGE;
  });

  /**
   * Shows the dialog on the picker, or on the character form when no character exists yet. `scenarioId` chooses a
   * scenario in advance, and its character too when the scenario is for one; `worldId` chooses a world, and the first
   * character that is linked to it. Either is ignored when it is no longer active. With neither, the world that filters
   * the list is chosen, so the new chat stays in it. The scenarios and the worlds are optional: a failure to load them
   * leaves the picker without that choice.
   */
  async open({ scenarioId = null, worldId = null }: Start = {}): Promise<void> {
    this.error.set(null);
    this.characterId.set('');
    this.otherIds.set([]);
    this.language.set('');
    this.scenarioId.set('');
    this.scenarios.set([]);
    this.worlds.set([]);
    this.worldIds.set([]);
    this.personas.set([]);
    this.personaId.set('');
    this.personaNote.set('');
    this.sharesMemory.set(false);
    this.personaChosen = false;
    this.resetForm();
    this.step.set('pick');
    this.loading.set(true);
    this.dialog().nativeElement.showModal();
    try {
      const [found, offered, offeredPersonas, offeredWorlds, links] = await Promise.all([
        this.store.listCharacters(),
        this.scenarioStore.listActive().catch((): readonly Scenario[] => []),
        this.personaStore.listActive().catch((): readonly Persona[] => []),
        this.loreLinks.activeWorlds().catch((): readonly LoreBook[] => []),
        worldId === null ? [] : this.loreLinks.ofBook(worldId).catch((): readonly LoreLink[] => []),
      ]);
      this.characters.set(found);
      this.scenarios.set(offered);
      this.personas.set(offeredPersonas);
      this.worlds.set(offeredWorlds);
      const wanted = worldId ?? (scenarioId === null ? this.store.world()?.id : undefined);
      this.worldIds.set(offeredWorlds.filter((world) => world.id === wanted).map((world) => world.id));
      const preselected = offered.find((scenario) => scenario.id === scenarioId);
      const forCharacter =
        found.find((character) => character.id === preselected?.character_id) ??
        found.find((character) => links.some((link) => link.character_id === character.id));
      this.characterId.set(forCharacter?.id ?? found[0]?.id ?? '');
      if (preselected !== undefined && this.choices().includes(preselected)) {
        this.scenarioId.set(preselected.id);
      }
      this.preselectPersona();
      // Only an empty list changes the step. showModal can paint the previous view before the loading state, and a
      // click on "new character" there must not be undone when the list arrives.
      if (found.length === 0) {
        this.step.set('create');
      }
    } catch (failure) {
      this.error.set(toApiError(failure));
    } finally {
      this.loading.set(false);
    }
  }

  protected close(): void {
    this.dialog().nativeElement.close();
  }

  protected showForm(): void {
    this.error.set(null);
    this.resetForm();
    this.step.set('create');
  }

  protected backToPicker(): void {
    this.error.set(null);
    this.step.set('pick');
  }

  protected async start(): Promise<void> {
    if (this.characterId() === '' || this.busy()) {
      return;
    }
    this.busy.set(true);
    this.error.set(null);
    try {
      await this.store.startChat({
        characterIds: [this.characterId(), ...this.otherIds()],
        language: this.language() || null,
        scenarioId: this.scenarioId() || null,
        personaId: this.personaId() || null,
        personaNote: this.personaNote(),
        sharesMemory: this.sharesMemory(),
        worldIds: this.worldIds(),
      });
      this.close();
    } catch (failure) {
      this.error.set(toApiError(failure));
    } finally {
      this.busy.set(false);
    }
  }

  protected async saveCharacter(event: Event): Promise<void> {
    event.preventDefault();
    this.attempted.set(true);
    if (!this.firstNameValid() || !this.lastNameValid() || !this.ageValid() || this.busy()) {
      return;
    }
    this.busy.set(true);
    this.error.set(null);
    try {
      const created = await this.store.createCharacter({
        first_name: this.firstName().trim(),
        last_name: this.lastName().trim() || null,
        age: Number(this.age().trim()),
        grammatical_gender: this.gender(),
        primary_language: this.primaryLanguage(),
        visual: { render_style: this.renderStyle() },
      });
      this.characters.update((current) => [created, ...current]);
      this.chooseCharacter(created.id);
      this.step.set('pick');
    } catch (failure) {
      this.error.set(toApiError(failure));
    } finally {
      this.busy.set(false);
    }
  }

  /** Chooses the first character, which then is not one of the others, and drops a scenario that it cannot use. */
  protected chooseCharacter(id: string): void {
    this.characterId.set(id);
    this.chooseOthers(this.otherIds().filter((other) => other !== id));
  }

  /** Chooses the other characters and drops a chosen scenario whose character is no longer among them. */
  protected chooseOthers(ids: readonly string[]): void {
    this.otherIds.set(ids);
    if (!this.choices().some((scenario) => scenario.id === this.scenarioId())) {
      this.scenarioId.set('');
    }
    this.preselectPersona();
  }

  /** Chooses a scenario (empty for none); the persona follows it until the user picks one by hand. */
  protected chooseScenario(id: string): void {
    this.scenarioId.set(id);
    this.preselectPersona();
  }

  /** Records a persona the user picked, which later scenario choices leave alone. */
  protected choosePersona(id: string): void {
    this.personaChosen = true;
    this.personaId.set(id);
  }

  /**
   * Sets the persona to the chosen scenario's when that persona is offered (active), else to the default, unless the
   * user already picked one. The server applies the same rule when no persona is sent.
   */
  private preselectPersona(): void {
    if (this.personaChosen) {
      return;
    }
    const scenario = this.scenarios().find((item) => item.id === this.scenarioId());
    const named = this.personas().find((persona) => persona.id === scenario?.persona_id);
    const fallback = this.personas().find((persona) => persona.is_default) ?? this.personas()[0];
    this.personaId.set(named?.id ?? fallback?.id ?? '');
  }

  protected toggleSharedMemory(event: Event): void {
    this.sharesMemory.set((event.target as HTMLInputElement).checked);
  }

  protected valueOf(event: Event): string {
    return (event.target as HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement).value;
  }

  protected asGender(value: string): GrammaticalGender {
    return GENDER_OPTIONS.find((option) => option.value === value)?.value ?? 'non_indicato';
  }

  protected closed(): void {
    this.error.set(null);
    this.busy.set(false);
  }

  private resetForm(): void {
    this.firstName.set('');
    this.lastName.set('');
    this.age.set('');
    this.gender.set('non_indicato');
    this.primaryLanguage.set(this.translator.language());
    this.renderStyle.set('anime');
    this.attempted.set(false);
  }
}
