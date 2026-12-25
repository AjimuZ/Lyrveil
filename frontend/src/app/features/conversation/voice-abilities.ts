// What the voice messages can do now: the settings, and which of the two models can work.
import { Injectable, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { VoiceAbilities } from './conversation.model';

/**
 * What `GET /voice` last said. No event tells when it changes, so the conversation reads it when a chat opens, when a
 * model has arrived and when the page is shown again. A read that fails leaves what was known.
 */
@Injectable({ providedIn: 'root' })
export class VoiceAbilitiesStore {
  private readonly api = inject(ApiClient);
  private readonly state = signal<VoiceAbilities | null>(null);
  private latest = 0;

  /** The last answer, null before the first one. */
  readonly abilities = this.state.asReadonly();
  /** The chat can offer the microphone: voice messages are on, and their text can be made. */
  readonly canRecord = computed(() => this.state()?.enabled === true && this.state()?.transcription_ready === true);

  /** A message of a character can be spoken: voice messages are on, and the model that speaks can work. */
  readonly canSpeak = computed(() => this.state()?.enabled === true && this.state()?.speech_ready === true);

  async refresh(): Promise<void> {
    const ticket = ++this.latest;
    try {
      const abilities = await firstValueFrom(this.api.get<VoiceAbilities>('/voice'));
      if (ticket === this.latest) {
        this.state.set(abilities);
      }
    } catch {
      // The connection notice of the shell says that Lyrveil does not answer.
    }
  }
}
