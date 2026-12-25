// lyr-character-voice: the voice that a character speaks with. The user hears the voices, chooses one and its speed.
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  effect,
  inject,
  input,
  signal,
  untracked,
} from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiError, toApiError } from '../../core/api/api-error';
import { VoicePlayer } from '../../core/audio/voice-player';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { ObIcon } from '../../shared/ui/icon';
import { VoiceAbilitiesStore } from '../conversation/voice-abilities';
import { CharactersStore } from './characters-store';
import { CharacterVoices, OfferedVoice, VOICE_SPEEDS, VoiceChoice, nearestSpeed, qualitiesOf, textsOf } from './voice.model';

/** How many voices show before **Mostra tutte le voci**: the first ones, which suit the character best. */
const RECOMMENDED = 3;
/** The start of the names that the player knows these sentences by. */
const SENTENCE = 'voice-of-';

/** What the list draws for one voice. */
interface VoiceRow {
  readonly id: string;
  readonly name: string;
  readonly about: string;
  /** What it has in common with the card, or an empty text. */
  readonly shared: string;
  /** The other characters that speak with it, or an empty text. */
  readonly usedBy: string;
  readonly current: boolean;
  readonly chosen: boolean;
  /** **Ascolta** was pressed: the sound is being made, or is heard. */
  readonly loading: boolean;
  readonly playing: boolean;
}

/**
 * The voice of a character (ADR 0095). The three voices that suit it best come first, each with how it sounds, what it
 * has in common with the card and who else speaks with it; the others show on request. The one it has, and the one
 * chosen here, are always in the list. A character that has never spoken has no voice yet: the first of the list is
 * chosen for it, and becomes its own when it speaks or when the user saves.
 *
 * **Ascolta** plays one sentence made for it, at its own speed whatever the speed of the chat's notes, and keeps it, so a
 * second tap is at once. It needs the model that speaks: without it the buttons are not there, and a note leads to
 * **Modelli AI**. A choice counts only once it is saved, from the next spoken message; the ones already received keep
 * their sound. The speed is sent only when the user touches it, so one given by the rules is not rounded.
 */
@Component({
  selector: 'lyr-character-voice',
  imports: [RouterLink, TranslatePipe, ObIcon],
  templateUrl: './character-voice.html',
  styleUrl: './character-voice.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CharacterVoice {
  readonly characterId = input.required<string>();
  readonly name = input.required<string>();
  /** The version of the card: another one can suit other voices, so the list is read again. */
  readonly version = input.required<number>();

  private readonly store = inject(CharactersStore);
  private readonly player = inject(VoicePlayer);
  private readonly translator = inject(Translator);
  private readonly abilities = inject(VoiceAbilitiesStore);

  protected readonly speeds = VOICE_SPEEDS;
  protected readonly voices = signal<CharacterVoices | null>(null);
  protected readonly loadError = signal<ApiError | null>(null);
  protected readonly actionError = signal<ApiError | null>(null);
  protected readonly saving = signal(false);
  protected readonly saved = signal(false);
  protected readonly all = signal(false);
  /** What the user has chosen and not saved, or null for what the character has. */
  private readonly picked = signal<string | null>(null);
  private readonly pickedSpeed = signal<number | null>(null);
  /** The voice whose sentence is being made. */
  private readonly making = signal<string | null>(null);
  protected readonly waiting = computed(() => this.making() !== null);
  /** The sentences made for this card, by `soundId`. */
  private readonly sentences = new Map<string, Blob>();
  private latestLoad = 0;
  private latestListen = 0;

  /** The model that speaks cannot work now, so no sentence can be heard. */
  protected readonly silent = computed(() => this.abilities.abilities()?.speech_ready === false);
  private readonly chosen = computed(() => {
    const voices = this.voices();
    return this.picked() ?? voices?.current?.voice ?? voices?.suggested.voice ?? '';
  });
  /** The speed that a voice has when the user touches nothing: the character's own, or the one of the rules. */
  private readonly ownSpeed = computed(() => this.voices()?.current?.speed ?? this.voices()?.suggested.speed ?? 1);
  protected readonly speed = computed(() => this.pickedSpeed() ?? nearestSpeed(this.ownSpeed()));
  protected readonly changed = computed(() => {
    const current = this.voices()?.current;
    return current === null || (current !== undefined && current.voice !== this.chosen()) || this.pickedSpeed() !== null;
  });
  protected readonly origin = computed<TextKey>(() => {
    const current = this.voices()?.current;
    if (current === null || current === undefined) {
      return 'profile.voice.none';
    }
    return current.chosen_by === 'user' ? 'profile.voice.byUser' : 'profile.voice.byRules';
  });
  protected readonly rows = computed<readonly VoiceRow[]>(() => {
    const voices = this.voices();
    const current = voices?.current?.voice;
    const chosen = this.chosen();
    return (voices?.voices ?? [])
      .filter((voice, place) => this.all() || place < RECOMMENDED || voice.voice === chosen || voice.voice === current)
      .map((voice) => this.row(voice, voice.voice === current, voice.voice === chosen));
  });

  constructor() {
    effect(() => {
      this.characterId();
      this.version();
      untracked(() => {
        this.picked.set(null);
        this.pickedSpeed.set(null);
        this.saved.set(false);
        this.forget();
        void this.load();
        void this.abilities.refresh();
      });
    });
    inject(DestroyRef).onDestroy(() => this.forget());
  }

  /** Reads the voices. Never rejects; the answer for a character or a card that is no longer shown is dropped. */
  protected async load(): Promise<void> {
    const ticket = ++this.latestLoad;
    this.loadError.set(null);
    try {
      const voices = await this.store.voices(this.characterId());
      if (ticket === this.latestLoad) {
        this.voices.set(voices);
      }
    } catch (failure) {
      if (ticket === this.latestLoad) {
        this.loadError.set(toApiError(failure));
      }
    }
  }

  protected pick(voice: string): void {
    this.saved.set(false);
    this.picked.set(voice);
  }

  protected pickSpeed(event: Event): void {
    this.saved.set(false);
    this.pickedSpeed.set(Number((event.target as HTMLSelectElement).value));
  }

  /** Plays the sentence of `voice`, or pauses it. The sentence is made at the first tap, which can take some seconds. */
  protected async listen(voice: string): Promise<void> {
    const ticket = ++this.latestListen;
    const speed = this.pickedSpeed();
    const id = this.soundId(voice);
    this.actionError.set(null);
    this.making.set(null);
    let sentence = this.sentences.get(id);
    if (sentence === undefined) {
      this.player.prepare();
      this.making.set(voice);
      try {
        sentence = await this.store.voicePreview(this.characterId(), choiceOf(voice, speed));
        this.sentences.set(id, sentence);
      } catch (failure) {
        if (ticket === this.latestListen) {
          this.actionError.set(toApiError(failure));
        }
        return;
      } finally {
        if (ticket === this.latestListen) {
          this.making.set(null);
        }
      }
      // Another voice was asked for meanwhile, or the page is gone.
      if (ticket !== this.latestListen) {
        return;
      }
    }
    this.player.toggle({ id, sound: sentence, ownSpeed: true });
  }

  protected async save(event: Event): Promise<void> {
    event.preventDefault();
    if (this.saving() || !this.changed()) {
      return;
    }
    const ticket = this.latestLoad;
    this.saving.set(true);
    this.saved.set(false);
    this.actionError.set(null);
    try {
      const voices = await this.store.chooseVoice(this.characterId(), choiceOf(this.chosen(), this.pickedSpeed()));
      if (ticket === this.latestLoad) {
        this.voices.set(voices);
        this.picked.set(null);
        this.pickedSpeed.set(null);
        this.saved.set(true);
      }
    } catch (failure) {
      this.actionError.set(toApiError(failure));
    } finally {
      this.saving.set(false);
    }
  }

  private row(voice: OfferedVoice, current: boolean, chosen: boolean): VoiceRow {
    const shared = this.words(textsOf(voice.reasons));
    const users = this.join(voice.used_by.map((user) => user.name));
    const heard = this.player.current() === this.soundId(voice.voice);
    return {
      id: voice.voice,
      name: this.translator.t(voice.gender === 'female' ? 'profile.voice.female' : 'profile.voice.male', {
        n: voice.voice.slice(1),
      }),
      about: this.words(qualitiesOf(voice)),
      shared: shared === '' ? '' : this.translator.t('profile.voice.shared', { words: shared }),
      usedBy: users === '' ? '' : this.translator.t('profile.voice.usedBy', { names: users }),
      current,
      chosen,
      loading: this.making() === voice.voice,
      playing: heard && (this.player.state() === 'playing' || this.player.state() === 'loading'),
    };
  }

  /** Names the sentence of `voice` at the speed on screen, for the player and for `sentences`. */
  private soundId(voice: string): string {
    return `${SENTENCE}${this.characterId()}-${voice}-${this.pickedSpeed() ?? this.ownSpeed()}`;
  }

  private words(keys: readonly TextKey[]): string {
    return this.join(keys.map((key) => this.translator.t(key)));
  }

  private join(items: readonly string[]): string {
    return new Intl.ListFormat(this.translator.locale(), { type: 'conjunction' }).format(items);
  }

  /** Lets go of the sentences: the one that plays ends, and one that is being made is not heard. */
  private forget(): void {
    this.latestListen += 1;
    this.making.set(null);
    this.sentences.clear();
    const current = this.player.current();
    if (current?.startsWith(SENTENCE)) {
      this.player.stop(current);
    }
  }
}

function choiceOf(voice: string, speed: number | null): VoiceChoice {
  return speed === null ? { voice } : { voice, speed };
}
