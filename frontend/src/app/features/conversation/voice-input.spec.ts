import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { SoundEffects } from '../../core/audio/sound-effects';
import { AUDIO_ELEMENT_FACTORY, VoicePlayer } from '../../core/audio/voice-player';
import { FakeAudio } from '../../core/audio/voice-player.testing';
import { RECORDING_HOST } from '../../core/audio/voice-recorder';
import { FakeMicrophone, setPageHidden } from '../../core/audio/voice-recorder.testing';
import { DecodedSound, MAX_FILE_BYTES, MAX_SECONDS, SAMPLE_RATE } from '../../core/audio/wav-encoder';
import { SECURE_PAGE } from '../../core/lan/secure-page';
import { Announcer } from '../../core/shell/announcer';
import { SOUND_DECODER, VoiceInput, WARNING_SECONDS } from './voice-input';
import { VoiceOutbox } from './voice-outbox';

const soundOf = (seconds: number): DecodedSound => ({
  sampleRate: SAMPLE_RATE,
  length: seconds * SAMPLE_RATE,
  numberOfChannels: 1,
  getChannelData: () => new Float32Array(seconds * SAMPLE_RATE),
});

describe('VoiceInput (T-VOC-12)', () => {
  let voice: VoiceInput;
  let outbox: VoiceOutbox;
  let microphone: FakeMicrophone;
  let audio: FakeAudio;
  let backend: HttpTestingController;
  /** What the browser makes of the recording. */
  let decoded: () => Promise<DecodedSound>;
  let said: string[];

  beforeEach(() => {
    vi.useFakeTimers();
    microphone = new FakeMicrophone();
    audio = new FakeAudio();
    decoded = () => Promise.resolve(soundOf(2));
    TestBed.configureTestingModule({
      providers: [
        VoiceInput,
        provideApi(),
        provideHttpClientTesting(),
        { provide: RECORDING_HOST, useValue: microphone.host },
        { provide: SECURE_PAGE, useValue: true },
        { provide: SOUND_DECODER, useValue: () => decoded() },
        { provide: AUDIO_ELEMENT_FACTORY, useValue: () => audio.element },
      ],
    });
    voice = TestBed.inject(VoiceInput);
    outbox = TestBed.inject(VoiceOutbox);
    backend = TestBed.inject(HttpTestingController);
    said = [];
    vi.spyOn(TestBed.inject(Announcer), 'announce').mockImplementation((text) => void said.push(text));
    voice.follow('c1');
  });

  afterEach(() => {
    setPageHidden(false);
    Reflect.deleteProperty(document, 'visibilityState');
    TestBed.resetTestingModule();
    vi.useRealTimers();
    vi.restoreAllMocks();
    expect(microphone.open).toBe(0);
  });

  /** Lets the promises settle and the effects run. */
  const settle = async (): Promise<void> => {
    await vi.advanceTimersByTimeAsync(0);
    TestBed.tick();
  };
  const waiting = (): string[] => [...outbox.drafts().keys()];
  const sent = (): string[] => outbox.outgoing().map((item) => item.conversationId);

  async function start(): Promise<void> {
    void voice.record();
    expect(voice.mode()).toBe('asking');
    microphone.allow();
    await settle();
    expect(voice.mode()).toBe('recording');
    microphone.speak('ciao');
  }

  it('records, waits to be heard and is sent once', async () => {
    await start();
    voice.stop();
    expect(voice.mode()).toBe('preparing');
    await settle();
    expect(voice.mode()).toBe('preview');
    expect(voice.preview()).toMatchObject({ durationMs: 2000, synthesized: false });
    expect([said, voice.notice()]).toEqual([['Registrazione pronta, 0:02.'], null]);

    voice.send();
    voice.send();
    expect([voice.mode(), waiting(), sent()]).toEqual(['none', [], ['c1']]);
    backend.expectOne('/api/v1/conversations/c1/voice-messages');
  });

  it('stops the preview that plays before the recording leaves, so that the sound of the send is heard', async () => {
    const player = TestBed.inject(VoicePlayer);
    const states: string[] = [];
    vi.spyOn(outbox, 'send').mockImplementation(() => void states.push(player.state()));
    await start();
    voice.stop();
    await settle();
    player.toggle({ id: voice.preview()?.id ?? '', sound: '/media/voice/a1' });
    audio.start();
    expect([player.state(), voice.mode()]).toEqual(['playing', 'preview']);
    voice.send();
    expect([states, voice.mode()]).toEqual([['idle'], 'none']);
  });

  it('is sent at once from the recording, and not twice', async () => {
    await start();
    voice.send();
    voice.send();
    expect(voice.mode()).toBe('preparing');
    await settle();
    expect([voice.mode(), waiting(), sent()]).toEqual(['none', [], ['c1']]);
    backend.expectOne('/api/v1/conversations/c1/voice-messages');
  });

  it('is thrown away in every step, also when it was about to be sent', async () => {
    void voice.record();
    voice.discard();
    microphone.allow();
    await settle();
    expect([voice.mode(), said]).toEqual(['none', []]);

    await start();
    voice.discard();
    await settle();
    await start();
    voice.send();
    voice.discard();
    await settle();
    await start();
    voice.stop();
    await settle();
    voice.discard();
    expect([voice.mode(), waiting(), sent()]).toEqual(['none', [], []]);
    expect(said.filter((text) => text === 'Registrazione eliminata.')).toHaveLength(3);
  });

  it('waits in its own chat when the user goes to another one, where a new one can start', async () => {
    await start();
    voice.follow('c2');
    expect([voice.mode(), microphone.open]).toEqual(['none', 0]);
    await start();
    expect(waiting()).toEqual(['c1']);
    voice.stop();
    await settle();
    expect(waiting()).toEqual(['c1', 'c2']);
    voice.discard();
    voice.follow('c1');
    expect(voice.mode()).toBe('preview');
  });

  it('withdraws the question for the microphone when the user leaves, and keeps a recording when the screen goes', async () => {
    void voice.record();
    voice.leave();
    // The browser may keep its question open for as long as it wants.
    expect(voice.mode()).toBe('none');
    microphone.allow();
    await settle();
    expect([voice.mode(), microphone.open, waiting()]).toEqual(['none', 0, []]);

    await start();
    voice.leave();
    await settle();
    expect(waiting()).toEqual(['c1']);
  });

  it('keeps what was said when the phone locks or the limit comes, and says why it ended', async () => {
    const play = vi.spyOn(TestBed.inject(SoundEffects), 'play');
    await start();
    voice.stop();
    await settle();
    voice.discard();
    expect(play).not.toHaveBeenCalled();
    said = [];

    await start();
    setPageHidden(true);
    await settle();
    expect(voice.mode()).toBe('preview');
    expect(voice.notice()).toBe('conv.voice.interrupted');
    expect(said).toHaveLength(1);
    setPageHidden(false);
    voice.discard();
    expect(voice.notice()).toBeNull();

    said = [];
    await start();
    await vi.advanceTimersByTimeAsync((MAX_SECONDS - WARNING_SECONDS) * 1000);
    TestBed.tick();
    expect([voice.ending(), said]).toEqual([true, ['Restano 15 secondi.']]);
    await vi.advanceTimersByTimeAsync(WARNING_SECONDS * 1000);
    await settle();
    expect([voice.mode(), voice.notice()]).toEqual(['preview', 'conv.voice.limit']);
    // Who speaks does not look at the screen (T-SND-02).
    expect(play.mock.calls).toEqual([['alert'], ['alert']]);
  });

  it('opens the help when there is no recording, in the chat that asked for it, and can try again', async () => {
    void voice.record();
    microphone.refuse('NotFoundError');
    await settle();
    expect([voice.mode(), voice.help()]).toEqual(['none', { chat: 'c1', problem: 'missing', file: null }]);
    voice.follow('c2');
    expect(voice.help()).toBeNull();
    voice.follow('c1');

    decoded = () => Promise.resolve(soundOf(0.5));
    await start();
    expect(voice.help()).toBeNull();
    voice.stop();
    await settle();
    expect([voice.mode(), voice.notice(), voice.help()]).toEqual(['none', 'conv.voice.no.tooShort', null]);
    expect(said).toEqual(['La registrazione è troppo breve: serve almeno un secondo.']);

    decoded = () => Promise.reject(new Error('unknown format'));
    await start();
    voice.stop();
    await settle();
    expect([voice.mode(), voice.notice(), voice.help()?.problem]).toEqual(['none', null, 'failed']);
    voice.dismiss();
    expect(voice.help()).toBeNull();
  });

  describe('a sound file in the place of a recording', () => {
    const refuse = async (): Promise<void> => {
      void voice.record();
      microphone.refuse('NotAllowedError');
      await settle();
    };

    it('waits to be heard, as a recording does, and is sent', async () => {
      await voice.choose(new Blob(['sound']));
      expect(voice.mode()).toBe('none');

      await refuse();
      void voice.choose(new Blob(['sound']));
      void voice.choose(new Blob(['sound']));
      expect([voice.mode(), voice.help()]).toEqual(['preparing', null]);
      await settle();
      expect([voice.mode(), said]).toEqual(['preview', ['Registrazione pronta, 0:02.']]);
      voice.send();
      expect(sent()).toEqual(['c1']);
      backend.expectOne('/api/v1/conversations/c1/voice-messages');
    });

    it('says why it cannot be used, beside why the microphone does not open', async () => {
      const after = async (file: Blob): Promise<unknown> => {
        await voice.choose(file);
        return [voice.mode(), voice.help()?.problem, voice.help()?.file];
      };
      await refuse();
      const problem = voice.help()?.problem;
      const huge = { size: MAX_FILE_BYTES + 1 } as Blob;
      expect(await after(huge)).toEqual(['none', problem, 'tooLong']);
      decoded = () => Promise.resolve(soundOf(0.5));
      expect(await after(new Blob(['short']))).toEqual(['none', problem, 'tooShort']);
      decoded = () => Promise.resolve(soundOf(MAX_SECONDS + 2));
      expect(await after(new Blob(['long']))).toEqual(['none', problem, 'tooLong']);
      decoded = () => Promise.reject(new Error('unknown format'));
      expect(await after(new Blob(['text']))).toEqual(['none', problem, 'unreadable']);
      expect(waiting()).toEqual([]);
    });

    it('can be thrown away while it is prepared, and waits in its own chat', async () => {
      await refuse();
      void voice.choose(new Blob(['sound']));
      voice.discard();
      await settle();
      expect([voice.mode(), waiting()]).toEqual(['none', []]);

      await refuse();
      void voice.choose(new Blob(['sound']));
      voice.follow('c2');
      await settle();
      expect([voice.mode(), waiting()]).toEqual(['none', ['c1']]);
    });
  });

  it('stops the note that plays, and ends when another one starts', async () => {
    const player = TestBed.inject(VoicePlayer);
    player.toggle({ id: 'a1', sound: '/media/voice/a1' });
    await start();
    expect(player.current()).toBeNull();
    player.toggle({ id: 'a1', sound: '/media/voice/a1' });
    TestBed.tick();
    await settle();
    expect(voice.mode()).toBe('preview');
  });
});
