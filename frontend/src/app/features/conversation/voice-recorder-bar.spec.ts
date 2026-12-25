import { provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { AUDIO_ELEMENT_FACTORY } from '../../core/audio/voice-player';
import { FakeAudio } from '../../core/audio/voice-player.testing';
import { METER_LEVELS, RECORDING_HOST } from '../../core/audio/voice-recorder';
import { FakeMicrophone } from '../../core/audio/voice-recorder.testing';
import { SAMPLE_RATE } from '../../core/audio/wav-encoder';
import { SECURE_PAGE } from '../../core/lan/secure-page';
import { SOUND_DECODER, VoiceInput } from './voice-input';
import { VoiceOutbox } from './voice-outbox';
import { VoiceRecorderBar } from './voice-recorder-bar';

const sound = {
  sampleRate: SAMPLE_RATE,
  length: 2 * SAMPLE_RATE,
  numberOfChannels: 1,
  getChannelData: () => new Float32Array(2 * SAMPLE_RATE),
};

describe('VoiceRecorderBar (T-VOC-12)', () => {
  let fixture: ComponentFixture<VoiceRecorderBar>;
  let voice: VoiceInput;
  let microphone: FakeMicrophone;

  beforeEach(() => {
    microphone = new FakeMicrophone();
    TestBed.configureTestingModule({
      providers: [
        VoiceInput,
        provideApi(),
        provideHttpClientTesting(),
        { provide: RECORDING_HOST, useValue: microphone.host },
        { provide: SECURE_PAGE, useValue: true },
        { provide: SOUND_DECODER, useValue: () => Promise.resolve(sound) },
        { provide: AUDIO_ELEMENT_FACTORY, useValue: () => new FakeAudio().element },
      ],
    });
    voice = TestBed.inject(VoiceInput);
    voice.follow('c1');
  });

  afterEach(() => {
    TestBed.resetTestingModule();
    expect(microphone.open).toBe(0);
  });

  const root = (): HTMLElement => fixture.nativeElement as HTMLElement;
  const settle = async (): Promise<void> => {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
  };
  const names = (): (string | null)[] =>
    Array.from(root().querySelectorAll('.composer > button, .field > button')).map((button) => button.getAttribute('aria-label'));
  const focused = (): string | null | undefined => document.activeElement?.getAttribute('aria-label');
  const press = async (key: string, repeat = false): Promise<boolean> => {
    const event = new KeyboardEvent('keydown', { key, repeat, bubbles: true, cancelable: true });
    document.activeElement?.dispatchEvent(event);
    await settle();
    return event.defaultPrevented;
  };

  async function draw(): Promise<void> {
    fixture = TestBed.createComponent(VoiceRecorderBar);
    await settle();
  }

  it('gives the focus to the control that matters in each step, and says each one', async () => {
    void voice.record();
    await draw();
    expect(root().querySelector('[role="group"]')?.getAttribute('aria-label')).toBe('Registrazione');
    expect(root().textContent).toContain('Attendo il microfono.');
    expect([names(), focused()]).toEqual([['Annulla'], 'Annulla']);

    microphone.allow();
    await settle();
    expect(names()).toEqual(['Elimina la registrazione', 'Ferma la registrazione', 'Invia']);
    expect(focused()).toBe('Ferma la registrazione');
    expect(root().querySelector('[role="timer"]')?.textContent).toBe('0:00');
    // One bar for each level, silent ones included.
    expect(root().querySelector('.meter path')?.getAttribute('d')?.match(/M/g)).toHaveLength(METER_LEVELS);

    microphone.speak('ciao');
    (document.activeElement as HTMLElement).click();
    await settle();
    expect(root().querySelector('lyr-voice-note')?.getAttribute('aria-label')).toBe('Messaggio vocale, 0:02');
    expect([names(), focused()]).toEqual([['Elimina la registrazione', 'Invia'], 'Invia']);
  });

  it('stops with Esc and never throws the recording away with it, and ignores a key held down', async () => {
    void voice.record();
    await draw();
    expect(await press('Enter', true)).toBe(true);
    expect(await press('Enter')).toBe(false);
    microphone.allow();
    await settle();
    microphone.speak('ciao');
    expect(await press('Escape')).toBe(true);
    expect(voice.mode()).toBe('preview');
    // The screen can use this one, for the find bar or a selection.
    expect(await press('Escape')).toBe(false);
    expect(voice.mode()).toBe('preview');
    root().querySelector<HTMLButtonElement>('button[aria-label="Elimina la registrazione"]')?.click();
    expect(voice.mode()).toBe('none');
  });

  it('withdraws the question for the microphone with Esc', async () => {
    void voice.record();
    await draw();
    await press('Escape');
    expect(voice.mode()).toBe('none');
    microphone.allow();
    await settle();
  });

  it('leaves the focus alone when it appears with a recording that was waiting', async () => {
    TestBed.inject(VoiceOutbox).keep('c1', { wav: new Blob(['sound']), durationMs: 2000, waveform: [] });
    await draw();
    expect(names()).toEqual(['Elimina la registrazione', 'Invia']);
    expect(document.activeElement).toBe(document.body);
  });
});
