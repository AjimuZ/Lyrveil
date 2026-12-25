// The sound of a message on the page: what it plays, how it moves, what it says to a screen reader.
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { AUDIO_ELEMENT_FACTORY, VOICE_RATE_STORAGE_KEY, VoicePlayer } from '../../core/audio/voice-player';
import { FakeAudio } from '../../core/audio/voice-player.testing';
import { VoiceView } from './voice-message';
import { VoiceNote } from './voice-note';

const note: VoiceView = {
  id: 'a1',
  sound: '/media/voice/a1',
  durationMs: 18_000,
  waveform: Array.from({ length: 64 }, (_, index) => (index < 32 ? 100 : 0)),
  synthesized: false,
};

describe('VoiceNote', () => {
  let audio: FakeAudio;
  let fixture: ComponentFixture<VoiceNote>;

  const host = (): HTMLElement => fixture.nativeElement as HTMLElement;
  const button = (name: string): HTMLButtonElement | null => host().querySelector(`button[aria-label="${name}"]`);
  const range = (): HTMLInputElement => host().querySelector('input[type="range"]') as HTMLInputElement;
  const bars = (part: 'played' | 'rest'): number =>
    (host().querySelector(`path.${part}`)?.getAttribute('d') ?? '').split('M').length - 1;
  const line = (): string => host().querySelector('.line')?.textContent?.trim() ?? '';

  async function show(view: VoiceView = note): Promise<void> {
    audio = new FakeAudio();
    TestBed.configureTestingModule({ providers: [{ provide: AUDIO_ELEMENT_FACTORY, useValue: () => audio.element }] });
    fixture = TestBed.createComponent(VoiceNote);
    fixture.componentRef.setInput('note', view);
    await fixture.whenStable();
  }

  beforeEach(() => localStorage.removeItem(VOICE_RATE_STORAGE_KEY));
  afterEach(() => localStorage.removeItem(VOICE_RATE_STORAGE_KEY));

  it('names itself with its length, and plays only when it is pressed', async () => {
    await show();
    expect([host().getAttribute('role'), host().getAttribute('aria-label')]).toEqual(['group', 'Messaggio vocale, 0:18']);
    expect([line(), bars('played'), bars('rest'), audio.sources.length]).toEqual(['0:18', 0, 32, 0]);

    button('Riproduci')?.click();
    audio.start();
    audio.currentTime = 9;
    await fixture.whenStable();
    expect([line(), bars('played'), bars('rest')]).toEqual(['0:09 / 0:18', 16, 16]);
    expect(range().getAttribute('aria-valuetext')).toBe('0:09 di 0:18');
    button('Pausa')?.click();
    await fixture.whenStable();
    expect([audio.paused, button('Riproduci') === null]).toEqual([true, false]);
  });

  it('draws the peaks two by two, with silence still visible', async () => {
    await show();
    const path = host().querySelector('path.rest')?.getAttribute('d') ?? '';
    expect(path.startsWith('M1 3V97M3 3V97')).toBe(true);
    expect(path.endsWith('M63 47V53')).toBe(true);
  });

  it('moves a second with the arrow keys and five with the page keys, and stays inside the sound', async () => {
    await show();
    const player = TestBed.inject(VoicePlayer);
    const press = async (key: string): Promise<number> => {
      const event = new KeyboardEvent('keydown', { key, cancelable: true });
      range().dispatchEvent(event);
      expect(event.defaultPrevented).toBe(true);
      await fixture.whenStable();
      return player.positionMs();
    };
    expect([await press('ArrowRight'), await press('PageUp'), await press('ArrowDown')]).toEqual([1000, 6000, 5000]);
    expect([await press('PageDown'), await press('ArrowLeft')]).toEqual([0, 0]);
    // Moving starts nothing.
    expect([player.state(), audio.paused]).toEqual(['paused', true]);

    range().value = '17500';
    range().dispatchEvent(new Event('input'));
    await fixture.whenStable();
    expect([await press('ArrowUp'), line()]).toEqual([18_000, '0:18 / 0:18']);
  });

  it('goes where a finger taps or slides, and leaves the drag of the mouse to the range', async () => {
    await show();
    const player = TestBed.inject(VoicePlayer);
    vi.spyOn(range(), 'getBoundingClientRect').mockReturnValue({ left: 100, width: 200 } as DOMRect);
    range().dispatchEvent(new MouseEvent('click', { clientX: 200 }));
    expect(player.positionMs()).toBe(9000);

    const slide = (pointerType: string, clientX: number, buttons = 1): number => {
      range().dispatchEvent(Object.assign(new MouseEvent('pointermove', { clientX, buttons }), { pointerType }));
      return player.positionMs();
    };
    expect([slide('touch', 150), slide('mouse', 250), slide('pen', 250, 0), slide('touch', 900)]).toEqual([4500, 4500, 4500, 18_000]);
  });

  it('changes the speed, written as the language writes it', async () => {
    await show();
    button('Velocità: 1×')?.click();
    await fixture.whenStable();
    expect(button('Velocità: 1,5×')?.textContent?.trim()).toBe('1,5×');
  });

  it('says that the sound cannot be had, and the button tries again', async () => {
    await show();
    button('Riproduci')?.click();
    audio.break();
    await fixture.whenStable();
    expect(host().querySelector('[role="status"]')?.textContent?.trim()).toBe('Audio non disponibile');
    button('Riproduci')?.click();
    expect(audio.sources).toHaveLength(2);
  });

  it('says that a voice is generated, and offers nothing to press while it is made', async () => {
    await show({ ...note, synthesized: true, sound: null, durationMs: 0, waveform: [] });
    expect(host().textContent).toContain('Preparo la voce…');
    expect(host().textContent).toContain("Voce generata dall'IA");
    expect(host().getAttribute('aria-label')).toBe('Messaggio vocale');
    expect(host().querySelectorAll('button, input')).toHaveLength(0);

    fixture.componentRef.setInput('note', { ...note, synthesized: true });
    await fixture.whenStable();
    expect(host().textContent).toContain("Voce generata dall'IA");
    expect(button('Riproduci')).not.toBeNull();
  });
});
