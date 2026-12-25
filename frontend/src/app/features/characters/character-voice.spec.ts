// **Voce** in the profile of a character (P24.9, ADR 0095): which voices show and what is said of them, the sentence of a
// voice, and what is sent when one is chosen.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { AUDIO_ELEMENT_FACTORY, VoicePlayer } from '../../core/audio/voice-player';
import { FakeAudio, fakeObjectUrls } from '../../core/audio/voice-player.testing';
import { CharacterVoice } from './character-voice';
import { CharacterVoices, OfferedVoice, nearestSpeed } from './voice.model';

const offered = (voice: string, overrides: Partial<OfferedVoice> = {}): OfferedVoice => ({
  voice,
  gender: voice.startsWith('F') ? 'female' : 'male',
  energy: 'steady',
  warmth: 'neutral',
  tone: 'medium',
  age: 'adult',
  reasons: [],
  used_by: [],
  ...overrides,
});

const VOICES: readonly OfferedVoice[] = [
  offered('F5', { energy: 'calm', warmth: 'warm', reasons: ['energy_calm', 'warmth_warm'] }),
  offered('F1', { energy: 'calm', tone: 'low', age: 'mature' }),
  offered('F2', {
    energy: 'lively',
    warmth: 'warm',
    tone: 'bright',
    age: 'young',
    used_by: [
      { id: 'c2', name: 'Rin' },
      { id: 'c3', name: 'Mio' },
    ],
  }),
  offered('F3'),
  offered('M1'),
];
const NONE: CharacterVoices = { current: null, suggested: { voice: 'F5', speed: 0.96 }, voices: VOICES };
const has = (voice: string, speed: number, chosen_by: 'rules' | 'user'): CharacterVoices => ({
  ...NONE,
  current: { voice, speed, chosen_by },
});

describe('CharacterVoice (T-VOC-12)', () => {
  const VOICE = '/api/v1/characters/c1/voice';
  const PREVIEW = '/api/v1/characters/c1/voice/preview';
  let backend: HttpTestingController;
  let fixture: ComponentFixture<CharacterVoice>;
  let root: HTMLElement;
  let audio: FakeAudio;
  let player: VoicePlayer;
  let urls: Set<string>;

  const settle = async (): Promise<void> => {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
  };
  const text = (selector: string): (string | undefined)[] =>
    Array.from(root.querySelectorAll(selector)).map((item) => item.textContent?.replace(/\s+/g, ' ').trim());
  const button = (name: string): HTMLButtonElement | undefined =>
    Array.from(root.querySelectorAll('button')).find(
      (item) => (item.getAttribute('aria-label') ?? item.textContent?.trim()) === name,
    );
  const press = async (name: string): Promise<void> => {
    button(name)?.click();
    await settle();
  };
  const choose = async (voice: string): Promise<void> => {
    root.querySelector<HTMLInputElement>(`#voice-${voice}`)?.click();
    await settle();
  };
  const slow = async (): Promise<void> => {
    const menu = root.querySelector('select') as HTMLSelectElement;
    menu.value = '0.9';
    menu.dispatchEvent(new Event('change'));
    await settle();
  };
  const checked = (): string | undefined => root.querySelector<HTMLInputElement>('input:checked')?.value;

  async function show(voices: CharacterVoices, speechReady = true): Promise<void> {
    fixture = TestBed.createComponent(CharacterVoice);
    root = fixture.nativeElement as HTMLElement;
    fixture.componentRef.setInput('characterId', 'c1');
    fixture.componentRef.setInput('name', 'Nerea');
    fixture.componentRef.setInput('version', 1);
    await settle();
    backend.expectOne(VOICE).flush(voices);
    backend
      .expectOne('/api/v1/voice')
      .flush({ enabled: true, replies: 'mirror', transcription_ready: true, speech_ready: speechReady });
    await settle();
  }

  beforeEach(() => {
    urls = fakeObjectUrls();
    audio = new FakeAudio();
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        provideApi(),
        provideHttpClientTesting(),
        { provide: AUDIO_ELEMENT_FACTORY, useValue: () => audio.element },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    player = TestBed.inject(VoicePlayer);
  });

  afterEach(() => backend.verify());

  it('shows the three voices that suit the character best, with how they sound and who else has them', async () => {
    await show(NONE);
    expect(text('.note')[0]).toContain('Nerea non ha ancora una voce.');
    expect(text('.name')).toEqual(['Voce femminile 5', 'Voce femminile 1', 'Voce femminile 2']);
    expect(text('.qualities')).toEqual([
      'calma, calda e adulta.',
      'calma, bassa e matura.',
      'vivace, calda, chiara e giovane.',
    ]);
    expect(text('.about')[0]).toContain('In comune con la scheda: calma e calda.');
    expect(text('.about')[2]).toContain('Già usata da Rin e Mio.');
    expect(checked()).toBe('F5');

    const more = button('Mostra tutte le voci');
    expect(more?.getAttribute('aria-expanded')).toBe('false');
    await press('Mostra tutte le voci');
    expect(text('.name').slice(3)).toEqual(['Voce femminile 3', 'Voce maschile 1']);
    await press('Mostra solo le più adatte');
    expect(text('.name')).toHaveLength(3);
  });

  it('always shows the voice that the character has, and says who chose it', async () => {
    await show(has('M1', 1, 'rules'));
    expect(text('.name')).toEqual(['Voce femminile 5', 'Voce femminile 1', 'Voce femminile 2', 'Voce maschile 1 Attuale']);
    expect(checked()).toBe('M1');
    expect(text('.note')[0]).toContain('Questa voce è stata scelta in base alla scheda.');
    expect(button('Salva la voce')?.getAttribute('aria-disabled')).toBe('true');
    await press('Salva la voce');
  });

  it('saves a voice without a speed that the user did not touch, and with it otherwise', async () => {
    await show(has('F5', 0.96, 'rules'));
    expect(root.querySelector('select')?.value).toBe('1');
    await choose('F1');
    await press('Salva la voce');
    const first = backend.expectOne(VOICE);
    expect([first.request.method, first.request.body]).toEqual(['PUT', { voice: 'F1' }]);
    first.flush(has('F1', 0.96, 'user'));
    await settle();
    expect(text('[role="status"]')).toEqual([
      'Voce salvata. Vale dal prossimo vocale di Nerea: quelli che hai già ricevuto restano come sono.',
    ]);
    expect(text('.note')[0]).toContain("Questa voce l'hai scelta tu.");
    expect(button('Salva la voce')?.getAttribute('aria-disabled')).toBe('true');

    await slow();
    expect(button('Salva la voce')?.getAttribute('aria-disabled')).toBeNull();
    expect(text('[role="status"]')).toEqual(['']);
    await press('Salva la voce');
    const second = backend.expectOne(VOICE);
    expect(second.request.body).toEqual({ voice: 'F1', speed: 0.9 });
    second.flush({ code: 'NOT_FOUND', detail: 'Il personaggio non esiste.' }, { status: 404, statusText: 'Not Found' });
    await settle();
    expect(text('.error[role="alert"]')).toEqual(['Il personaggio non esiste.']);
    // The choice stays, to be sent again.
    expect(root.querySelector('select')?.value).toBe('0.9');
  });

  it('plays a sentence of a voice as it is, keeps it, and makes another one for another speed', async () => {
    await show(NONE);
    await press('Ascolta: Voce femminile 1');
    expect(text('[role="status"]')).toEqual(['Preparo la voce…']);
    const request = backend.expectOne(PREVIEW);
    expect(request.request.body).toEqual({ voice: 'F1' });
    request.flush(new Blob(['RIFF'], { type: 'audio/wav' }));
    await settle();
    audio.start();
    await settle();
    expect([player.state(), urls.size]).toEqual(['playing', 1]);
    await press('Metti in pausa: Voce femminile 1');
    expect(player.state()).toBe('paused');
    await press('Ascolta: Voce femminile 1');
    expect(player.state()).toBe('loading');

    await slow();
    await press('Ascolta: Voce femminile 1');
    const again = backend.expectOne(PREVIEW);
    expect(again.request.body).toEqual({ voice: 'F1', speed: 0.9 });
    // The page goes before the sentence is made: it is not heard, and the one that was there ends.
    fixture.destroy();
    again.flush(new Blob(['RIFF'], { type: 'audio/wav' }));
    await new Promise((resolve) => setTimeout(resolve));
    expect([player.current(), urls.size]).toEqual([null, 0]);
  });

  it('plays only the last voice asked for, and says why one could not be heard', async () => {
    await show(NONE);
    await press('Ascolta: Voce femminile 5');
    await press('Ascolta: Voce femminile 2');
    const [first, second] = backend.match(PREVIEW);
    first?.flush(new Blob(['RIFF']));
    await settle();
    expect(player.current()).toBeNull();
    const problem = { code: 'SPEECH_TIMEOUT', detail: 'La voce è occupata o troppo lenta. Riprova tra poco.' };
    second?.flush(new Blob([JSON.stringify(problem)]), { status: 503, statusText: 'Service Unavailable' });
    await vi.waitFor(async () => {
      await settle();
      expect(text('.error[role="alert"]')).toEqual([problem.detail]);
    });
    expect(text('[role="status"]')).toEqual(['']);
  });

  it('lets the user choose without the model that speaks, and leads to its download', async () => {
    await show(NONE, false);
    expect(root.querySelectorAll('.voice button')).toHaveLength(0);
    expect(text('.note')[1]).toContain('per ascoltare le voci serve il modello della voce');
    expect(root.querySelector('.note a')?.getAttribute('href')).toBe('/settings/models');
    expect(root.querySelectorAll('input[type="radio"]')).toHaveLength(3);
  });

  it('reads the voices again for another version of the card, and after a failure', async () => {
    await show(NONE);
    await choose('F2');
    fixture.componentRef.setInput('version', 2);
    await settle();
    backend.expectOne('/api/v1/voice').flush(null, { status: 502, statusText: 'Bad Gateway' });
    backend.expectOne(VOICE).flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    await settle();
    expect(root.querySelector('.banner [role="alert"]')).not.toBeNull();
    await press('Riprova');
    backend.expectOne(VOICE).flush(NONE);
    await settle();
    expect(checked()).toBe('F5');
  });
});

describe('nearestSpeed', () => {
  it('gives the step that is nearest to a speed of the rules', () => {
    expect([0.8, 0.92, 0.96, 1.04, 1.08, 1.2].map(nearestSpeed)).toEqual([0.9, 0.9, 1, 1, 1.1, 1.1]);
  });
});
