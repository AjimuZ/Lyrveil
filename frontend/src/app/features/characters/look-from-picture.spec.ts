// T-CHR-25, the button that reads the look of a character in a picture: one request at a time, what it says of each
// answer, and what it lets go of.
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { Translator } from '../../core/i18n/translator';
import { MAX_UPLOAD_BYTES } from './asset.model';
import { LookFromPicture } from './look-from-picture';
import { LookReading, LookState } from './look-reading';

const LOOK = '/api/v1/look';
const NO_TAGS: LookReading['visual']['identity_en'] = {
  hair_color: null,
  hair_length: null,
  hairstyle: [],
  eye_color: null,
  skin: null,
  face: [],
  marks: [],
  accessories: [],
};
const NOTHING: LookReading['visual'] = {
  hair: '',
  eyes: '',
  face: '',
  distinctive_marks: '',
  accessories: '',
  clothing: '',
  identity_en: NO_TAGS,
  usual_outfit_en: [],
};
const GREEN_EYES: LookReading = {
  people: 'one',
  fields: ['eyes'],
  visual: { ...NOTHING, eyes: 'Occhi verdi.', identity_en: { ...NO_TAGS, eye_color: 'green eyes' } },
};

describe('LookFromPicture (T-CHR-25)', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<LookFromPicture>;
  let root: HTMLElement;
  let read: LookReading[];
  let picked: number;
  let revoked: ReturnType<typeof vi.fn>;

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  const button = (text: string): HTMLButtonElement | undefined =>
    [...root.querySelectorAll('button')].find((item) => item.textContent?.trim() === text);
  const choose = (): HTMLButtonElement => {
    const found = button("Ricava l'aspetto da un'immagine");
    if (found === undefined) {
      throw new Error('the button is not there');
    }
    return found;
  };
  const chooser = (): HTMLInputElement => {
    const found = root.querySelector<HTMLInputElement>('input[type="file"]');
    if (found === null) {
      throw new Error('the file input is not there');
    }
    return found;
  };
  const text = (selector: string): string | undefined =>
    root.querySelector(selector)?.textContent?.replace(/\s+/g, ' ').trim();
  const preview = (): string | null | undefined => root.querySelector('img')?.getAttribute('src');

  const asked = (): TestRequest => backend.expectOne((r) => r.method === 'GET' && r.url === LOOK);

  /** Answers the question whether a picture can be read, which the component asks when it appears. */
  function answerState(state: LookState): Promise<void> {
    asked().flush({ state });
    return settle();
  }

  /** Watches the dialog of the browser, which opens only while a press is recent. */
  function watchDialog(recentPress = true): ReturnType<typeof vi.fn> {
    const userActivation = { configurable: true, value: { isActive: recentPress } };
    Object.defineProperty(navigator, 'userActivation', userActivation);
    return vi.spyOn(chooser(), 'click').mockImplementation(() => undefined);
  }

  /** Chooses `file` in the dialog of the browser. */
  async function pick(file = new File(['x'], 'Il mio disegno.png', { type: 'image/png' })): Promise<void> {
    Object.defineProperty(chooser(), 'files', { configurable: true, value: { length: 1, item: () => file } });
    chooser().dispatchEvent(new Event('change', { bubbles: true }));
    await settle();
  }

  const posted = (): TestRequest => backend.expectOne((r) => r.method === 'POST' && r.url === LOOK);

  async function answer(reading: LookReading): Promise<void> {
    posted().flush(reading);
    await settle();
  }

  async function refuse(code: string, status: number): Promise<void> {
    posted().flush({ code, detail: 'Un testo del server.' }, { status, statusText: 'Refused' });
    await settle();
  }

  beforeEach(async () => {
    let pictures = 0;
    revoked = vi.fn();
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: () => `blob:${++pictures}` });
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: revoked });
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting(), provideRouter([])] });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(LookFromPicture);
    fixture.componentRef.setInput('outcome', '');
    fixture.componentRef.setInput('disabled', false);
    read = [];
    picked = 0;
    fixture.componentInstance.lookRead.subscribe((reading) => read.push(reading));
    fixture.componentInstance.picked.subscribe(() => (picked += 1));
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
  });

  afterEach(() => {
    Reflect.deleteProperty(navigator, 'userActivation');
    backend.verify();
  });

  it('says beside the button what is read, what is not, and which pictures may be used', async () => {
    await answerState('ready');
    const described = (choose().getAttribute('aria-describedby') ?? '').split(' ');
    const notes = described.map((id) => text(`#${id}`)).join(' ');
    expect(notes).toContain('Il viso non viene copiato: volto e corpo li scrivi tu.');
    expect(notes).toContain("L'immagine resta su questo computer e non viene salvata.");
    expect(notes).toContain('Non usare foto di persone reali senza il loro consenso.');
    expect(chooser().accept).toBe('image/png,image/jpeg,image/webp');
    expect(text('[role="status"]')).toBe('');
    expect(preview()).toBeUndefined();
  });

  it('sends the picture without the name of its file, shows it, and hands the reading over', async () => {
    await answerState('ready');
    await pick();
    expect([fixture.componentInstance.reading(), picked]).toEqual([true, 1]);
    expect(text('[role="status"]')).toBe("Guardo l'immagine…");
    expect(preview()).toBe('blob:1');

    const request = posted();
    const body = request.request.body as FormData;
    const picture = body.get('picture') as File;
    expect([picture.name, picture.type, body.get('language')]).toEqual(['picture', 'image/png', 'it']);
    request.flush(GREEN_EYES);
    fixture.componentRef.setInput('outcome', 'Ho compilato: occhi. Controlla che vada bene.');
    await settle();
    expect(read).toEqual([GREEN_EYES]);
    expect(fixture.componentInstance.reading()).toBe(false);
    expect(text('[role="status"]')).toBe('Ho compilato: occhi. Controlla che vada bene.');
    expect(preview()).toBe('blob:1');
    expect(revoked).not.toHaveBeenCalled();

    // The picture goes with the words that are about it.
    fixture.componentRef.setInput('outcome', '');
    await settle();
    expect(preview()).toBeUndefined();
  });

  it('asks for the texts in the language of the interface', async () => {
    await answerState('ready');
    await TestBed.inject(Translator).use('en');
    await pick();
    const request = posted();
    expect((request.request.body as FormData).get('language')).toBe('en');
    request.flush(GREEN_EYES);
  });

  it('reads the last picture chosen, and ends the request of the one before', async () => {
    await answerState('ready');
    await pick();
    const first = posted();
    await pick();
    expect(first.cancelled).toBe(true);
    expect(revoked.mock.calls).toEqual([['blob:1']]);
    expect(preview()).toBe('blob:2');
    await answer(GREEN_EYES);
    expect(read).toEqual([GREEN_EYES]);
  });

  it('stops when the user cancels, with the focus back on the button', async () => {
    await answerState('ready');
    await pick();
    const request = posted();
    button('Annulla')?.click();
    await settle();
    expect(request.cancelled).toBe(true);
    expect(revoked).toHaveBeenCalledWith('blob:1');
    expect(text('[role="status"]')).toBe('');
    expect(button('Annulla')).toBeUndefined();
    expect(document.activeElement).toBe(choose());
    expect(read).toEqual([]);
  });

  it('moves the focus from the cancel button, which goes away when a reading ends, to the button', async () => {
    await answerState('ready');
    await pick();
    button('Annulla')?.focus();
    await answer(GREEN_EYES);
    expect(button('Annulla')).toBeUndefined();
    expect(document.activeElement).toBe(choose());

    await pick();
    button('Annulla')?.focus();
    await refuse('LOOK_PICTURE_REFUSED', 422);
    expect(document.activeElement).toBe(choose());

    // A focus that is elsewhere stays there.
    await pick();
    choose().blur();
    await answer(GREEN_EYES);
    expect(document.activeElement).toBe(document.body);
  });

  it('ends the request and lets go of the picture when the screen is left', async () => {
    await answerState('ready');
    await pick();
    const request = posted();
    fixture.destroy();
    expect(request.cancelled).toBe(true);
    expect(revoked).toHaveBeenCalledWith('blob:1');
  });

  it('says why a picture gives nothing, and hands nothing over', async () => {
    await answerState('ready');
    const reasons: readonly [LookReading['people'], string][] = [
      ['several', "Nell'immagine c'è più di una persona. Scegline una con una persona sola."],
      ['none', "Nell'immagine non vedo una persona."],
      ['one', 'Non ho riconosciuto niente che possa scrivere.'],
    ];
    for (const [people, reason] of reasons) {
      await pick();
      expect(root.querySelector('[role="alert"]'), people).toBeNull();
      await answer({ people, fields: [], visual: NOTHING });
      expect(text('[role="alert"]')).toBe(reason);
      expect(root.querySelector('[role="alert"] a')).toBeNull();
      expect(preview()).toBeUndefined();
    }
    expect(read).toEqual([]);
  });

  it('says why the server read nothing, and where the missing model is', async () => {
    await answerState('ready');
    await pick();
    await refuse('LOOK_PICTURE_REFUSED', 422);
    expect(text('[role="alert"]')).toBe("Questa immagine non si può usare per un personaggio. Scegline un'altra.");
    await pick();
    await refuse('LOOK_UNAVAILABLE', 503);
    expect(text('[role="alert"]')).toBe('Il servizio che legge le immagini non risponde. Riprova tra poco.');
    expect(root.querySelector('[role="alert"] a')).toBeNull();

    // The model can have gone since the screen was opened.
    await pick();
    await refuse('LOOK_MODEL_MISSING', 503);
    expect(text('[role="alert"]')).toBe("Per leggere un'immagine serve un modello da 446 MB. Apri Modelli AI");
    expect(root.querySelector('[role="alert"] a')?.getAttribute('href')).toBe('/settings/models');
    expect([fixture.componentInstance.reading(), read]).toEqual([false, []]);
  });

  it('refuses by itself a file of another type and one that is too big', async () => {
    await answerState('ready');
    await pick(new File(['x'], 'nota.txt', { type: 'text/plain' }));
    expect(text('[role="alert"]')).toBe("Il file non è un'immagine PNG, JPEG o WebP valida.");
    const big = new File(['x'], 'grande.png', { type: 'image/png' });
    Object.defineProperty(big, 'size', { value: MAX_UPLOAD_BYTES + 1 });
    await pick(big);
    expect(text('[role="alert"]')).toBe('Il contenuto supera la dimensione consentita.');
    backend.expectNone((r) => r.method === 'POST');
  });

  it('asks again at a press after an answer that says no, and says what is missing', async () => {
    await answerState('missing');
    const opened = watchDialog();
    expect(choose().disabled).toBe(false);
    expect(root.querySelector('[role="alert"]')).toBeNull();
    choose().focus();
    choose().click();
    await settle();
    expect(text('[role="status"]')).toBe("Controllo se posso leggere un'immagine…");
    expect(choose().disabled).toBe(false);
    // A second press waits for the same answer.
    choose().click();
    await answerState('missing');
    expect(text('[role="alert"]')).toBe("Per leggere un'immagine serve un modello da 446 MB. Apri Modelli AI");
    expect(root.querySelector('[role="alert"] a')?.getAttribute('href')).toBe('/settings/models');

    // The model is there now, and its service is not.
    choose().click();
    await settle();
    expect(root.querySelector('[role="alert"]')).toBeNull();
    await answerState('unavailable');
    expect(text('[role="alert"]')).toBe('Il servizio che legge le immagini non risponde. Riprova tra poco.');
    expect(root.querySelector('[role="alert"] a')).toBeNull();
    expect(text('[role="status"]')).toBe('');

    choose().click();
    asked().error(new ProgressEvent('error'));
    await settle();
    expect(text('[role="alert"]')).toBe('Lyrveil non risponde. Controlla che sia avviato e riprova.');
    expect(document.activeElement).toBe(choose());
    expect(opened).not.toHaveBeenCalled();
  });

  it('opens the choice of a picture as soon as the service is back', async () => {
    await answerState('unavailable');
    const opened = watchDialog();
    choose().click();
    await answerState('ready');
    expect(opened).toHaveBeenCalledTimes(1);
    expect(text('[role="status"]')).toBe('');
    // From here on a press asks nothing.
    choose().click();
    expect(opened).toHaveBeenCalledTimes(2);

    // A picture that the service did not read is an answer too.
    await pick();
    await refuse('LOOK_UNAVAILABLE', 503);
    choose().click();
    await answerState('ready');
    expect(opened).toHaveBeenCalledTimes(3);
  });

  it('asks for another press when the answer comes too late for the browser to open the choice', async () => {
    await answerState('unavailable');
    const opened = watchDialog(false);
    choose().focus();
    choose().click();
    await answerState('ready');
    expect(opened).not.toHaveBeenCalled();
    expect(text('[role="status"]')).toBe("Ora posso leggere un'immagine: premi di nuovo.");
    expect(document.activeElement).toBe(choose());
    choose().click();
    await settle();
    expect(opened).toHaveBeenCalledTimes(1);
    expect(text('[role="status"]')).toBe('');
  });

  it('opens nothing on a screen that was left before the answer', async () => {
    await answerState('unavailable');
    const opened = watchDialog();
    choose().click();
    const request = asked();
    fixture.destroy();
    expect(request.cancelled).toBe(true);
    expect(opened).not.toHaveBeenCalled();
  });

  it('lets the user choose a picture while nothing is known, and only while the screen allows it', async () => {
    asked().flush(null, { status: 500, statusText: 'Error' });
    await settle();
    const opened = watchDialog();
    choose().click();
    expect(opened).toHaveBeenCalledTimes(1);
    fixture.componentRef.setInput('disabled', true);
    await settle();
    expect(choose().disabled).toBe(true);
  });
});
