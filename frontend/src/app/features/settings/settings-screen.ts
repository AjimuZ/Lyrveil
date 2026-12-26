// Screen 8 of docs/frontend.md: the settings hub. The default persona, the settings the backend has, and the links to
// the other settings screens.
import {
  ChangeDetectionStrategy,
  Component,
  OnDestroy,
  OnInit,
  computed,
  effect,
  inject,
  signal,
  untracked,
} from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiError, toApiError } from '../../core/api/api-error';
import { SoundEffects } from '../../core/audio/sound-effects';
import { SOUND_VOLUMES, SoundVolume, isSoundVolume } from '../../core/audio/sound-recipes';
import { INTERFACE_LANGUAGES, InterfaceLanguage, isInterfaceLanguage } from '../../core/i18n/language';
import { LanguageSwitch } from '../../core/i18n/language-switch';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { vramInGigabytes } from '../../core/shell/runtime-status';
import { TEXT_SIZE_STEPS, TextSize, TextSizeStep, isTextSizeStep } from '../../core/shell/text-size';
import { ObAvatar } from '../../shared/ui/avatar';
import { ObIcon } from '../../shared/ui/icon';
import { ObPill } from '../../shared/ui/pill';
import { GrammaticalGender } from '../chats/chats.model';
import { VoiceAbilitiesStore } from '../conversation/voice-abilities';
import { ModelDownloadsStore } from '../models/model-downloads-store';
import { ModelSettingsStore } from '../models/model-settings-store';
import { Persona } from '../personas/persona.model';
import { PersonasStore } from '../personas/personas-store';
import { ResourcesStore } from '../resources/resources-store';
import { AppSettingsStore } from './app-settings-store';
import { VOICE_REPLIES, VoiceReplies, isVoiceReplies } from './app-settings.model';
import { speechStatus } from './speech-status';

const GENDER_TEXT = {
  femminile: 'settings.persona.gender.femminile',
  maschile: 'settings.persona.gender.maschile',
  non_indicato: 'settings.persona.gender.non_indicato',
} as const satisfies Record<GrammaticalGender, TextKey>;

/** Each language's name, written in that language, so it is found whatever the interface shows. */
const LANGUAGE_NAMES = {
  it: 'settings.language.it',
  en: 'settings.language.en',
} as const satisfies Record<InterfaceLanguage, TextKey>;

const TEXT_SIZE_NAMES = {
  small: 'settings.textSize.small',
  normal: 'settings.textSize.normal',
  large: 'settings.textSize.large',
  larger: 'settings.textSize.larger',
} as const satisfies Record<TextSizeStep, TextKey>;

const SOUND_VOLUME_NAMES = {
  low: 'settings.sounds.low',
  normal: 'settings.sounds.normal',
  high: 'settings.sounds.high',
} as const satisfies Record<SoundVolume, TextKey>;

const VOICE_REPLIES_TEXT = {
  never: { name: 'settings.voiceReplies.never', hint: 'settings.voiceReplies.neverHint' },
  mirror: { name: 'settings.voiceReplies.mirror', hint: 'settings.voiceReplies.mirrorHint' },
  sometimes: { name: 'settings.voiceReplies.sometimes', hint: 'settings.voiceReplies.sometimesHint' },
} as const satisfies Record<VoiceReplies, { readonly name: TextKey; readonly hint: TextKey }>;

/** What the daily maximum of spontaneous messages can be: 1 to 24 (docs/scheduler.md, Per-conversation settings). */
const PROACTIVE_CAPS = Array.from({ length: 24 }, (_, index) => index + 1);

/**
 * The hub of `/settings`, laid out as a settings list. A card shows the default persona (from `GET /personas`; there is
 * always exactly one) with the link to **Le tue persone**. **Generali** has the interface language of this browser (Italian
 * or English, ADR 0059; a change reloads the app in it), **Dimensione dei messaggi** with a sample under it, also of this
 * browser, the **Effetti sonori** switch, of this browser too, with their volume and a sample under it while it is on (ADR
 * 0121), the **Tempo reale** switch (`chat.real_time`, ADR 0061), the
 * **Messaggi spontanei** switch (`proactive.enabled`, ADR 0086) with **Massimo al giorno** under it while it is on, the
 * **Foto su richiesta** switch (`images.auto_detect_requests`), the **Foto proposte dal personaggio** switch
 * (`images.contextual_enabled`, ADR 0117) and the **Modalità diagnostica** switch: the keys `PATCH /settings` accepts.
 * The link to **Microfono dal telefono** (ADR 0093) reads its own state.
 * **Messaggi vocali** has the switch of the voice messages (`voice.enabled`, ADR 0094) and **Risposte vocali dei
 * personaggi** (`voice.replies`), with a line that says what the chosen one does. Under them the link to **Modelli AI**
 * says whether the two speech models can work, or what is in the way; it is read again when one of them arrives.
 * **Intelligenza artificiale** links to **Modelli AI**, with the active text and image models' names, and to
 * **Risorse AI**, with the card's memory in use; the hub holds the resources store while it is open. **Dati e backup**
 * links to the backups page. The settings of docs/frontend.md that have no API yet (time zone, the characters'
 * default language and the first-start notice) and an Info section are not drawn (ADR 0057).
 */
@Component({
  selector: 'lyr-settings-screen',
  imports: [RouterLink, TranslatePipe, ObAvatar, ObIcon, ObPill],
  templateUrl: './settings-screen.html',
  styleUrl: './settings-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SettingsScreen implements OnInit, OnDestroy {
  protected readonly settings = inject(AppSettingsStore);
  private readonly personas = inject(PersonasStore);
  private readonly models = inject(ModelSettingsStore);
  private readonly resources = inject(ResourcesStore);
  private readonly downloads = inject(ModelDownloadsStore);
  private readonly voice = inject(VoiceAbilitiesStore);
  private readonly translator = inject(Translator);
  private readonly languageSwitch = inject(LanguageSwitch);
  protected readonly textSize = inject(TextSize);
  protected readonly sounds = inject(SoundEffects);
  private latestPersonaRead = 0;

  protected readonly persona = signal<Persona | null>(null);
  protected readonly personaLoading = signal(true);
  protected readonly personaError = signal<ApiError | null>(null);

  /** The display names of the active text and image models, joined; null until the model settings are read. */
  protected readonly modelNames = computed(() => {
    const settings = this.models.settings();
    if (settings === null) {
      return null;
    }
    const names = [
      settings.text.find((profile) => profile.id === settings.active.text)?.display_name,
      settings.image.find((profile) => profile.id === settings.active.image)?.display_name,
    ].filter((name) => name !== undefined && name !== '');
    return names.length === 0 ? null : names.join(' · ');
  });

  /** The card's memory in use and in total, in GB, or null while it is unknown. */
  protected readonly vram = computed(() => vramInGigabytes(this.resources.snapshot()?.vram, this.translator.locale()));

  /** How the two models of the voice messages are. */
  protected readonly speech = computed(() => speechStatus(this.voice.abilities(), this.downloads.profiles()));

  protected readonly proactiveCaps = PROACTIVE_CAPS;
  /** The group of the last change. */
  private readonly changedGroup = signal<'general' | 'voice'>('general');
  protected readonly voiceReplies = VOICE_REPLIES;
  protected readonly voiceRepliesText = VOICE_REPLIES_TEXT;
  protected readonly languages = INTERFACE_LANGUAGES;
  protected readonly languageNames = LANGUAGE_NAMES;
  /** The interface language in use. */
  protected readonly language = computed(() => this.translator.language());
  /** True after the browser refused to store a new language, which then did not change. */
  protected readonly languageRefused = signal(false);
  protected readonly textSizes = TEXT_SIZE_STEPS;
  protected readonly textSizeNames = TEXT_SIZE_NAMES;
  /** True after the browser refused to store the size of the messages, which lasts until a reload. */
  protected readonly textSizeRefused = signal(false);
  protected readonly soundVolumes = SOUND_VOLUMES;
  protected readonly soundVolumeNames = SOUND_VOLUME_NAMES;
  /** True after the browser refused to store the switch or the volume of the sounds, which then lasts until a reload. */
  protected readonly soundsRefused = signal(false);

  constructor() {
    // No event tells what the speech service can do: it is asked at the start, and when a model of it comes or goes.
    effect(() => {
      this.downloads.missingSpeech();
      untracked(() => void this.voice.refresh());
    });
  }

  ngOnInit(): void {
    void this.settings.load();
    void this.models.load();
    void this.loadPersona();
    this.resources.acquire();
    this.downloads.acquire();
  }

  ngOnDestroy(): void {
    this.resources.release();
    this.downloads.release();
  }

  /** Reads the default persona. A read that a newer one overtook is dropped. */
  protected async loadPersona(): Promise<void> {
    const ticket = ++this.latestPersonaRead;
    this.personaLoading.set(true);
    try {
      const active = await this.personas.listActive();
      if (ticket === this.latestPersonaRead) {
        this.persona.set(active.find((persona) => persona.is_default) ?? null);
        this.personaError.set(null);
      }
    } catch (failure) {
      if (ticket === this.latestPersonaRead) {
        this.personaError.set(toApiError(failure));
      }
    } finally {
      if (ticket === this.latestPersonaRead) {
        this.personaLoading.set(false);
      }
    }
  }

  protected genderText(persona: Persona): TextKey {
    return GENDER_TEXT[persona.grammatical_gender];
  }

  /**
   * Applies the chosen interface language: stores it and reloads the app in it. When the browser refuses to store it
   * the menu goes back to the language in use and an alert says so.
   */
  protected changeLanguage(event: Event): void {
    const select = event.target as HTMLSelectElement;
    const chosen = select.value;
    if (!isInterfaceLanguage(chosen) || chosen === this.language()) {
      return;
    }
    const changed = this.languageSwitch.change(chosen);
    this.languageRefused.set(!changed);
    if (!changed) {
      select.value = this.language();
    }
  }

  /** Applies the chosen size of the messages at once and stores it in this browser. */
  protected changeTextSize(event: Event): void {
    const chosen = (event.target as HTMLSelectElement).value;
    if (isTextSizeStep(chosen)) {
      this.textSizeRefused.set(!this.textSize.choose(chosen));
    }
  }

  /** Switches the sound effects of this browser at once. Switched on, they are heard, so the user knows what they are. */
  protected toggleSounds(event: Event): void {
    const { checked } = event.target as HTMLInputElement;
    this.soundsRefused.set(!this.sounds.turn(checked));
    if (checked) {
      this.sounds.sample();
    }
  }

  /** Applies the chosen volume at once and lets the user hear it. */
  protected changeSoundVolume(event: Event): void {
    const chosen = (event.target as HTMLSelectElement).value;
    if (isSoundVolume(chosen)) {
      this.soundsRefused.set(!this.sounds.setVolume(chosen));
      this.sounds.sample();
    }
  }

  /**
   * Sends the switch's new state. While a change is saving the switch is only `aria-disabled`, never natively
   * disabled, because a disabled element loses the keyboard focus; the store refuses the overlapping change. After a
   * refusal the switch shows the value to display again; it is set by hand, because the binding does not touch the
   * element when the value it last wrote has not changed.
   */
  protected async toggleRealTime(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    if (!(await this.change('general', () => this.settings.setRealTime(input.checked)))) {
      input.checked = this.settings.realTime();
    }
  }

  /** Sends the new state of **Messaggi spontanei**, like toggleRealTime. */
  protected async toggleProactive(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    if (!(await this.change('general', () => this.settings.setProactive(input.checked)))) {
      input.checked = this.settings.proactive();
    }
  }

  /** Sends the chosen daily maximum; after a refusal the menu shows the value in force again. */
  protected async changeProactiveCap(event: Event): Promise<void> {
    const select = event.target as HTMLSelectElement;
    if (!(await this.change('general', () => this.settings.setProactiveDailyCap(Number(select.value))))) {
      select.value = String(this.settings.proactiveDailyCap());
    }
  }

  /** Sends the photo switch's new state, like toggleRealTime. */
  protected async togglePhotoRequests(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    if (!(await this.change('general', () => this.settings.setPhotoRequests(input.checked)))) {
      input.checked = this.settings.photoRequests();
    }
  }

  /** Sends the new state of **Foto proposte dal personaggio**, like toggleRealTime. */
  protected async toggleContextualPhotos(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    if (!(await this.change('general', () => this.settings.setContextualPhotos(input.checked)))) {
      input.checked = this.settings.contextualPhotos();
    }
  }

  /** Makes a change of the group's settings. A change that another one is saving is refused without a new failure. */
  private change(group: 'general' | 'voice', send: () => Promise<boolean>): Promise<boolean> {
    if (!this.settings.saving()) {
      this.changedGroup.set(group);
    }
    return send();
  }

  /** The failure of the last change when that change was made in the group, so the reason stands beside the control. */
  protected failureIn(group: 'general' | 'voice'): ApiError | null {
    return this.changedGroup() === group ? this.settings.actionError() : null;
  }

  /** Sends the new state of **Messaggi vocali**, like toggleRealTime. */
  protected async toggleVoiceMessages(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    if (!(await this.change('voice', () => this.settings.setVoiceMessages(input.checked)))) {
      input.checked = this.settings.voiceMessages();
    }
  }

  /** Sends when characters answer with their voice; after a refusal the menu shows the value in force again. */
  protected async changeVoiceReplies(event: Event): Promise<void> {
    const select = event.target as HTMLSelectElement;
    const chosen = select.value;
    if (isVoiceReplies(chosen) && !(await this.change('voice', () => this.settings.setVoiceReplies(chosen)))) {
      select.value = this.settings.voiceReplies();
    }
  }

  /** Sends the diagnostic switch's new state, like toggleRealTime. */
  protected async toggleDiagnosticMode(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    if (!(await this.change('general', () => this.settings.setDiagnosticMode(input.checked)))) {
      input.checked = this.settings.diagnosticMode();
    }
  }
}
