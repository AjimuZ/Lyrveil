// Whether voice messages can be recorded now: the switch in the settings and the model that transcribes.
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

  /** The chat can offer the microphone: voice messages are on, and their text can be made. */
  readonly canRecord = computed(() => this.state()?.enabled === true && this.state()?.transcription_ready === true);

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
