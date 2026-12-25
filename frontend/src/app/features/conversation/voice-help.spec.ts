import { provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { AUDIO_ELEMENT_FACTORY } from '../../core/audio/voice-player';
import { FakeAudio } from '../../core/audio/voice-player.testing';
import { RECORDING_HOST } from '../../core/audio/voice-recorder';
import { FakeMicrophone } from '../../core/audio/voice-recorder.testing';
import { SECURE_PAGE } from '../../core/lan/secure-page';
import { PHONE, Phone } from '../../core/shell/phone';
import { find, findAll, nth } from '../../shared/ui/test-dom';
import { VoiceHelp } from './voice-help';
import { SOUND_DECODER, VoiceInput } from './voice-input';

describe('VoiceHelp (T-VOC-12)', () => {
  const originalDialog = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };
  let fixture: ComponentFixture<VoiceHelp>;
  let voice: VoiceInput;
  let microphone: FakeMicrophone;
  let closed: number;

  beforeAll(() => {
    // jsdom does not implement modal dialogs: the stubs keep the attribute and the close event of a browser.
    HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
      this.setAttribute('open', '');
    };
    HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
      this.removeAttribute('open');
      this.dispatchEvent(new Event('close'));
    };
  });

  afterAll(() => {
    HTMLDialogElement.prototype.showModal = originalDialog.showModal;
    HTMLDialogElement.prototype.close = originalDialog.close;
  });

  afterEach(() => {
    TestBed.resetTestingModule();
    expect(microphone.open).toBe(0);
  });

  const settle = async (): Promise<void> => {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
  };
  const dialog = (): HTMLDialogElement => find<HTMLDialogElement>(fixture.nativeElement as HTMLElement, 'dialog');
  const isOpen = (): boolean => dialog().hasAttribute('open');
  /** What the dialog offers: its links and its buttons, in their order. */
  const choices = (): string[] => findAll(dialog(), 'a, button').map((control) => control.textContent.trim());
  const press = async (name: string): Promise<void> => {
    findAll(dialog(), 'button').find((button) => button.textContent.trim() === name)?.click();
    await settle();
  };
  /** Picks a file as a browser does: the hidden input holds it, then `change` fires. */
  const pick = async (input: HTMLInputElement): Promise<void> => {
    const file = new File(['sound'], 'nota.m4a');
    Object.defineProperty(input, 'files', { configurable: true, value: { length: 1, item: () => file } });
    input.dispatchEvent(new Event('change', { bubbles: true }));
    await settle();
  };

  async function draw(options: { phone?: Phone; secure?: boolean } = {}): Promise<void> {
    microphone = new FakeMicrophone();
    closed = 0;
    TestBed.configureTestingModule({
      providers: [
        VoiceInput,
        provideRouter([]),
        provideApi(),
        provideHttpClientTesting(),
        { provide: RECORDING_HOST, useValue: microphone.host },
        { provide: SECURE_PAGE, useValue: options.secure ?? true },
        { provide: PHONE, useValue: options.phone ?? null },
        { provide: SOUND_DECODER, useValue: () => Promise.reject(new Error('unknown format')) },
        { provide: AUDIO_ELEMENT_FACTORY, useValue: () => new FakeAudio().element },
      ],
    });
    voice = TestBed.inject(VoiceInput);
    voice.follow('c1');
    fixture = TestBed.createComponent(VoiceHelp);
    fixture.componentInstance.closed.subscribe(() => (closed += 1));
    await settle();
    expect(isOpen()).toBe(false);
  }

  it('says the reason, asks again from the tap and closes', async () => {
    await draw();
    void voice.record();
    microphone.refuse('NotFoundError');
    await settle();
    expect(isOpen()).toBe(true);
    expect(find(dialog(), '[role="alert"]').textContent).toBe("Non c'è nessun microfono.");
    expect(choices()).toEqual(['Riprova', 'Scegli un file audio', 'Chiudi']);

    await press('Riprova');
    expect([isOpen(), voice.mode(), closed]).toEqual([false, 'asking', 0]);
    microphone.refuse('NotFoundError');
    await settle();
    expect(isOpen()).toBe(true);
    await press('Chiudi');
    expect([isOpen(), voice.help(), closed]).toEqual([false, null, 1]);
  });

  it('closes with Esc too', async () => {
    await draw();
    void voice.record();
    microphone.refuse('NotFoundError');
    await settle();
    // What a browser does for Esc.
    dialog().close();
    await settle();
    expect([isOpen(), voice.help(), closed]).toEqual([false, null, 1]);
  });

  it('leads to the page that turns the microphone on where the page is not secure', async () => {
    await draw({ secure: false });
    await voice.record();
    await settle();
    expect(choices()).toEqual(['Attiva il microfono su questo dispositivo', 'Scegli un file audio', 'Chiudi']);
    expect(find(dialog(), 'a').getAttribute('href')).toBe('/settings/phone');
    expect(microphone.asked).toBe(0);
  });

  it('says why a chosen file cannot be used, and lets the user choose again', async () => {
    await draw();
    void voice.record();
    microphone.refuse('NotFoundError');
    await settle();
    await pick(find<HTMLInputElement>(dialog(), 'input[type="file"]'));
    expect([isOpen(), closed]).toEqual([true, 0]);
    expect(findAll(dialog(), '[role="alert"]').map((line) => line.textContent)).toEqual([
      'Questo file audio non si può usare. Prova con un file M4A, MP3 o WAV.',
    ]);
    expect(dialog().textContent).toContain("Non c'è nessun microfono.");
    expect(choices()).toContain('Scegli un file audio');
  });

  it('explains the way of an iPhone, and opens the recorder of an Android phone', async () => {
    await draw({ phone: 'iphone', secure: false });
    await voice.record();
    await settle();
    expect(findAll(dialog(), 'ol li')).toHaveLength(3);
    // With `audio/*` alone an iPhone offers its camera.
    expect(find<HTMLInputElement>(dialog(), 'input').accept).toContain('.m4a');
    TestBed.resetTestingModule();

    await draw({ phone: 'android', secure: false });
    await voice.record();
    await settle();
    expect(findAll(dialog(), 'ol')).toEqual([]);
    expect(choices()).toContain("Registra con l'app del telefono");
    const inputs = findAll<HTMLInputElement>(dialog(), 'input');
    expect(inputs.map((input) => [input.accept, input.hasAttribute('capture')])).toEqual([
      ['audio/*', true],
      ['audio/*', false],
    ]);
    const opened = vi.spyOn(nth(inputs, 0), 'click');
    await press("Registra con l'app del telefono");
    expect(opened).toHaveBeenCalledOnce();
  });
});
