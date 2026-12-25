import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { VoiceAbilities } from './conversation.model';
import { VoiceAbilitiesStore } from './voice-abilities';

const abilities = (overrides: Partial<VoiceAbilities> = {}): VoiceAbilities => ({
  enabled: true,
  replies: 'mirror',
  transcription_ready: true,
  speech_ready: false,
  ...overrides,
});

describe('VoiceAbilitiesStore (T-VOC-12)', () => {
  it('offers the microphone while voice messages are on and can be transcribed, and keeps what it knew on a failure', async () => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting()] });
    const store = TestBed.inject(VoiceAbilitiesStore);
    const backend = TestBed.inject(HttpTestingController);
    expect(store.canRecord()).toBe(false);

    const read = async (answer: VoiceAbilities): Promise<boolean> => {
      const reading = store.refresh();
      backend.expectOne('/api/v1/voice').flush(answer);
      await reading;
      return store.canRecord();
    };
    expect(await read(abilities())).toBe(true);
    expect(await read(abilities({ transcription_ready: false }))).toBe(false);
    expect(await read(abilities({ enabled: false }))).toBe(false);
    expect(await read(abilities())).toBe(true);

    const failing = store.refresh();
    backend.expectOne('/api/v1/voice').flush(null, { status: 502, statusText: 'Bad Gateway' });
    await failing;
    expect(store.canRecord()).toBe(true);

    // The answer to an earlier question comes late.
    const [first, second] = [store.refresh(), store.refresh()];
    const [late, last] = backend.match('/api/v1/voice');
    last?.flush(abilities());
    late?.flush(abilities({ enabled: false }));
    await Promise.all([first, second]);
    expect(store.canRecord()).toBe(true);
  });
});
