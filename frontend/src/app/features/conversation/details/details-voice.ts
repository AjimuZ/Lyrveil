// lyr-details-voice: when the character of the open chat answers with its voice.
import { ChangeDetectionStrategy, Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { RouterLink } from '@angular/router';

import { toApiError } from '../../../core/api/api-error';
import { TranslatePipe } from '../../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../../core/i18n/translator';
import { ObIcon } from '../../../shared/ui/icon';
import { ChatVoiceReplies } from '../../chats/chats.model';
import { VoiceReplies } from '../../settings/app-settings.model';
import { ConversationStore } from '../conversation-store';
import { SPOKEN_LANGUAGES } from '../conversation.model';
import { VoiceAbilitiesStore } from '../voice-abilities';

/** The choices of the menu, in its order. The three that say when have the names they have in **Impostazioni**. */
const CHOICES = [
  { value: 'default', name: 'conv.details.voice.default' },
  { value: 'never', name: 'settings.voiceReplies.never' },
  { value: 'mirror', name: 'settings.voiceReplies.mirror' },
  { value: 'sometimes', name: 'settings.voiceReplies.sometimes' },
] as const satisfies readonly { readonly value: ChatVoiceReplies; readonly name: TextKey }[];

const HINTS = {
  never: 'conv.details.voice.neverHint',
  mirror: 'conv.details.voice.mirrorHint',
  sometimes: 'conv.details.voice.sometimesHint',
} as const satisfies Record<VoiceReplies, TextKey>;

/** Why no reply can be spoken now, and where to change that. */
interface Obstacle {
  readonly text: TextKey;
  readonly link: string;
  readonly linkText: TextKey;
}

/**
 * **Risposte vocali** of one chat (ADR 0095): **Come nelle impostazioni**, which every chat starts with, or a rule of its
 * own. The line under the name says what the rule in force does, so the first choice tells what the settings say. A
 * choice is saved at once with `PATCH /conversations/{id}` and counts from the next reply; one that is refused is put
 * back, with the reason under it. While voice messages are off, or the voice is not on this computer, a note says that
 * every reply is written, with the way there. A chat in a language that no voice speaks does not show the row at all.
 */
@Component({
  selector: 'lyr-details-voice',
  imports: [RouterLink, TranslatePipe, ObIcon],
  templateUrl: './details-voice.html',
  styleUrl: './details-voice.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DetailsVoice {
  private readonly store = inject(ConversationStore);
  private readonly voice = inject(VoiceAbilitiesStore);
  private readonly translator = inject(Translator);

  protected readonly choices = CHOICES;
  protected readonly saving = signal(false);
  /** Why the last choice was not saved, or null when it was. */
  protected readonly refusal = signal<string | null>(null);

  protected readonly shown = computed(() =>
    SPOKEN_LANGUAGES.has(this.store.conversation()?.effective_language ?? ''),
  );
  protected readonly value = computed<ChatVoiceReplies>(() => this.store.conversation()?.voice_replies ?? 'default');
  /** The rule in force, or null while the settings are not known. */
  private readonly rule = computed<VoiceReplies | null>(() => {
    const own = this.value();
    return own === 'default' ? (this.voice.abilities()?.replies ?? null) : own;
  });
  protected readonly hint = computed<TextKey | null>(() => {
    const rule = this.rule();
    return rule === null ? null : HINTS[rule];
  });
  protected readonly obstacle = computed<Obstacle | null>(() => {
    const abilities = this.voice.abilities();
    if (abilities === null || this.rule() === 'never') {
      return null;
    }
    if (!abilities.enabled) {
      return { text: 'conv.details.voice.off', link: '/settings', linkText: 'conv.details.proactive.openSettings' };
    }
    return abilities.speech_ready
      ? null
      : { text: 'conv.details.voice.notReady', link: '/settings/models', linkText: 'models.open' };
  });
  /** The ids of the lines that say more of the menu, as its description; null while there is none. */
  protected readonly descriptions = computed(
    () =>
      [this.hint() === null ? '' : 'dtl-voice-hint', this.obstacle() === null ? '' : 'dtl-voice-obstacle']
        .join(' ')
        .trim() || null,
  );
  private readonly chatId = computed(() => this.store.conversation()?.id ?? null);

  constructor() {
    // The docked panel stays while the chat beside it changes: the reason of a refusal belongs to the chat it was for.
    effect(() => {
      this.chatId();
      untracked(() => this.refusal.set(null));
    });
  }

  /** Sends the choice. While one is being saved another is put back, which keeps the focus on the menu. */
  protected async choose(event: Event): Promise<void> {
    const select = event.target as HTMLSelectElement;
    const chosen = CHOICES.find((choice) => choice.value === select.value)?.value;
    if (chosen === undefined || this.saving()) {
      select.value = this.value();
      return;
    }
    const chat = this.chatId();
    this.saving.set(true);
    this.refusal.set(null);
    try {
      await this.store.setVoiceReplies(chosen);
    } catch (failure) {
      if (chat === this.chatId()) {
        const { detail, textKey } = toApiError(failure);
        this.refusal.set(detail ?? this.translator.t(textKey));
        select.value = this.value();
      }
    } finally {
      this.saving.set(false);
    }
  }
}
