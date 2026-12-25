// **Ascolta** on a written message of the character: asks for its sound, and starts it once it is there.
import { DOCUMENT } from '@angular/common';
import { Injectable, computed, effect, inject, signal, untracked } from '@angular/core';

import { VoicePlayer } from '../../core/audio/voice-player';
import { Translator } from '../../core/i18n/translator';
import { Announcer } from '../../core/shell/announcer';
import { ConversationStore } from './conversation-store';
import { Message, SPOKEN_LANGUAGES, voiceUrl } from './conversation.model';
import { VoiceAbilitiesStore } from './voice-abilities';
import { VoiceInput } from './voice-input';

/** How long after the tap a sound still starts by itself. Later the user is doing something else, and finds it ready. */
export const LISTEN_WAIT_MS = 30_000;

/**
 * The sounds that the user asks for in the open chat (ADR 0095). Asking is the one case in which a sound starts without
 * a tap on its play button, because the tap on **Ascolta** was for it: only the last one asked for, only within
 * `LISTEN_WAIT_MS`, and never over another sound, over a recording or in a hidden page. It then waits in its bubble.
 *
 * The message shows what happens to the sound. A screen reader hears that it is being made, and that it is ready or
 * could not be made. Provided by the conversation screen, and needs an injection context that ends with it.
 */
@Injectable()
export class VoiceRequest {
  private readonly store = inject(ConversationStore);
  private readonly abilities = inject(VoiceAbilitiesStore);
  private readonly input = inject(VoiceInput);
  private readonly player = inject(VoicePlayer);
  private readonly announcer = inject(Announcer);
  private readonly translator = inject(Translator);
  private readonly document = inject(DOCUMENT);

  /** The message whose sound is on its way, and when it was asked for. */
  private readonly awaited = signal<{ readonly id: string; readonly since: number } | null>(null);

  /** Whether a message of the open chat can be spoken now: its language, the chat, the settings and the model allow it. */
  private readonly available = computed(() => {
    const chat = this.store.conversation();
    return this.abilities.canSpeak() && chat?.status === 'active' && SPOKEN_LANGUAGES.has(chat.effective_language);
  });

  constructor() {
    effect(() => {
      const awaited = this.awaited();
      const voice = this.store.messages().find((message) => message.id === awaited?.id)?.voice;
      if (awaited === null || voice?.status === 'queued') {
        return;
      }
      untracked(() => {
        this.awaited.set(null);
        if (voice?.status === 'ready') {
          this.start(voice.id, Date.now() - awaited.since);
        } else if (voice?.status === 'failed') {
          this.announcer.announce(this.translator.t('conv.voice.notMade'));
        }
      });
    });
  }

  /** Whether **Ascolta** is offered on `message`: a finished text of the character that has no sound to play. */
  offeredOn(message: Message): boolean {
    return (
      message.author === 'character' &&
      message.kind === 'text' &&
      (message.status === 'complete' || message.status === 'interrupted') &&
      message.content.trim() !== '' &&
      (message.voice === null || message.voice === undefined || message.voice.status === 'failed') &&
      this.available()
    );
  }

  /** Asks for the sound of `message`. Call it from the tap or the key: some browsers let a sound start only after one. */
  async ask(message: Message): Promise<void> {
    const since = Date.now();
    this.player.prepare();
    this.awaited.set(null);
    this.announcer.announce(this.translator.t('conv.voice.making'));
    if (await this.store.speak(message)) {
      this.awaited.set({ id: message.id, since });
    }
  }

  private start(voiceId: string, waitedMs: number): void {
    const busy = this.player.state() === 'playing' || this.player.state() === 'loading';
    const watching = this.document.visibilityState !== 'hidden' && this.input.mode() === 'none';
    if (waitedMs <= LISTEN_WAIT_MS && watching && !busy) {
      this.player.toggle({ id: voiceId, sound: voiceUrl(voiceId) });
    } else {
      this.announcer.announce(this.translator.t('conv.voice.made'));
    }
  }
}
