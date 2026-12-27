// T-CHR-30, the card of another application at the opening question: what the user sees of it, what can be corrected,
// and when its picture can be chosen. The notice on uploads beside that picture is T-CHR-22.
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { AiCardPanel } from './ai-card-panel';
import { AiCardStart } from './ai-card-start';
import { AiCardReading } from './ai-card.model';
import { LookReading } from './look-reading';

const CARD: AiCardReading = {
  name: 'Mia Rossi',
  first_name: 'Mia',
  text: 'Name: Mia Rossi\n\nDescription:\nMia is 24.',
  shortened: [],
  warnings: [],
  left_out: { instructions: false, notes: false, greetings: 0 },
  lore_entries: 0,
  picture_state: 'none',
  picture: null,
};
const PICTURED: AiCardReading = {
  ...CARD,
  picture_state: 'ready',
  picture: { media_type: 'image/png', data_base64: btoa('pixel') },
};
const LOOK = { people: 'one', fields: ['eyes'], visual: { eyes: 'Occhi verdi.' } } as unknown as LookReading;

describe('AiCardPanel (T-CHR-30)', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<AiCardPanel>;
  let start: AiCardStart;
  let root: HTMLElement;
  let looks: LookReading[];

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  function find<T extends HTMLElement>(selector: string): T {
    const found = root.querySelector<T>(selector);
    if (found === null) {
      throw new Error(`nothing matches ${selector}`);
    }
    return found;
  }
  const words = (element: Element | null): string => element?.textContent?.replace(/\s+/g, ' ').trim() ?? '';
  const button = (text: string): HTMLButtonElement | undefined =>
    [...root.querySelectorAll('button')].find((item) => words(item) === text);
  const said = (): string => words(root);
  const state = (): string => words(root.querySelector('[data-testid="ai-card-state"]'));
  const checkbox = (): HTMLInputElement | null => root.querySelector('input[type="checkbox"]');
  /** The texts that a screen reader reads with `element`. */
  const describing = (element: HTMLElement): string =>
    (element.getAttribute('aria-describedby') ?? '')
      .split(' ')
      .map((id) => words(root.querySelector(`#${id}`)))
      .join(' ');

  /** Chooses a file in the dialog of the browser. Returns its request, still without an answer. */
  async function pick(): Promise<TestRequest> {
    const chooser = find<HTMLInputElement>('input[type="file"]');
    const file = new File(['x'], 'mia.png', { type: 'image/png' });
    Object.defineProperty(chooser, 'files', { configurable: true, value: { length: 1, item: () => file } });
    chooser.dispatchEvent(new Event('change', { bubbles: true }));
    await settle();
    return backend.expectOne('/api/v1/characters/ai-card');
  }

  async function show(reading: AiCardReading): Promise<void> {
    (await pick()).flush(reading);
    await settle();
  }

  async function refuse(code: string, detail: string): Promise<void> {
    (await pick()).flush({ code, detail }, { status: 422, statusText: 'Unprocessable Content' });
    await settle();
  }

  /** Answers the question whether a picture can be looked at. */
  async function lookModel(answer: 'ready' | 'missing'): Promise<void> {
    backend.expectOne((r) => r.method === 'GET' && r.url === '/api/v1/look').flush({ state: answer });
    await settle();
  }
  const lookAsked = (): TestRequest => backend.expectOne((r) => r.method === 'POST' && r.url === '/api/v1/look');

  beforeEach(async () => {
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: () => 'blob:card' });
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn() });
    TestBed.configureTestingModule({ providers: [AiCardStart, provideApi(), provideHttpClientTesting()] });
    backend = TestBed.inject(HttpTestingController);
    start = TestBed.inject(AiCardStart);
    fixture = TestBed.createComponent(AiCardPanel);
    fixture.componentRef.setInput('disabled', false);
    looks = [];
    fixture.componentInstance.lookAsked.subscribe((look) => looks.push(look));
    root = fixture.nativeElement as HTMLElement;
    await settle();
  });

  afterEach(() => backend.verify());

  it('says what becomes of the file beside the button that takes it', async () => {
    const choose = button('Parti da una character card');
    expect(choose).toBeDefined();
    const note = describing(find('button'));
    expect(note).toContain('Un file PNG o JSON fatto per altre app di chat.');
    expect(note).toContain('Il file resta su questo computer e non viene salvato.');
    expect(root.querySelector('details')).toBeNull();

    const request = await pick();
    expect(state()).toBe('Leggo la card…');
    request.flush(CARD);
    await settle();
    expect(state()).toBe('');
    expect(said()).not.toContain('Un file PNG o JSON');
  });

  it('shows the text that the model will read, and what the file loses, with the focus on the name', async () => {
    const left_out = { instructions: true, notes: true, greetings: 2 };
    await show({ ...CARD, shortened: ['description', 'examples'], left_out });
    expect(words(find('h3'))).toBe('Card di Mia Rossi');
    expect(document.activeElement).toBe(find('h3'));
    expect(said()).toContain('Accorciati perché troppo lunghi: descrizione, messaggi di esempio.');
    expect(said()).toContain(
      "Non uso: le istruzioni per il modello, le note dell'autore, altri 2 saluti iniziali.",
    );
    expect(root.querySelector('[role="alert"]')).toBeNull();

    const text = find<HTMLTextAreaElement>('textarea');
    expect(find<HTMLDetailsElement>('details').open).toBe(false);
    // axe counts no name that comes from a text scrolled out of the screen, so the box has its own.
    expect([text.getAttribute('aria-label'), text.getAttribute('aria-labelledby')]).toEqual([
      words(find('summary')),
      null,
    ]);
    expect([text.value, text.maxLength]).toEqual([CARD.text, 30_000]);
    text.value = 'Name: Mia';
    text.dispatchEvent(new Event('input', { bubbles: true }));
    expect(start.card()?.text).toBe('Name: Mia');

    button('Togli la card')?.click();
    await settle();
    expect(start.card()).toBeNull();
    expect(document.activeElement).toBe(button('Parti da una character card'));
  });

  it('opens the text and names the parts when something in it must change', async () => {
    const warnings = [
      { section: 'description', reason: 'minor' },
      { section: 'personality', reason: 'likeness' },
    ] as const;
    await show({ ...CARD, warnings });
    const alert = words(root.querySelector('[role="alert"]'));
    expect(alert).toContain('In «descrizione» una frase parla di bambini.');
    expect(alert).toContain('In «personalità» si dice che somiglia a una persona.');
    expect(find<HTMLDetailsElement>('details').open).toBe(true);
  });

  it('says why a file cannot be used', async () => {
    const reason = "In questa immagine non c'è una card.";
    await refuse('IMPORT_INVALID', reason);
    expect(words(root.querySelector('[role="alert"]'))).toBe(reason);
    await refuse('REAL_PERSON_REFUSED', 'Un testo del server.');
    expect(words(root.querySelector('[role="alert"]'))).toBe(
      'Questa card porta il nome di una persona reale. Lyrveil crea solo persone inventate.',
    );
    await show(CARD);
    expect(root.querySelector('[role="alert"]')).toBeNull();
  });

  it('offers the picture once it was looked at, off, beside the notice on uploads (T-CHR-22)', async () => {
    await show(PICTURED);
    expect(state()).toBe("Controllo l'immagine della card…");
    expect(checkbox()).toBeNull();
    await lookModel('ready');
    lookAsked().flush(LOOK);
    await settle();

    expect(state()).toBe('');
    const box = find<HTMLInputElement>('input[type="checkbox"]');
    expect([words(box.closest('label')), box.checked]).toEqual(["Usa l'immagine della card come ritratto", false]);
    const notes = describing(box);
    expect(notes).toContain('La uso solo se il personaggio avrà lo stesso nome della card');
    expect(notes).toContain('Non usare foto di persone reali senza il loro consenso.');
    expect(notes).not.toContain("Nessuno l'ha controllata");
    box.click();
    expect(start.card()?.usePicture).toBe(true);

    button("Ricava l'aspetto dall'immagine della card")?.click();
    expect(looks).toEqual([LOOK]);
  });

  it('says that nobody looked at the picture, or that it cannot be used', async () => {
    await show(PICTURED);
    await lookModel('missing');
    expect(describing(find('input[type="checkbox"]'))).toContain("Nessuno l'ha controllata");
    expect(button("Ricava l'aspetto dall'immagine della card")).toBeUndefined();

    await show(PICTURED);
    await lookModel('ready');
    lookAsked().flush({ code: 'LOOK_PICTURE_REFUSED' }, { status: 422, statusText: 'Unprocessable Content' });
    await settle();
    expect(checkbox()).toBeNull();
    expect(root.querySelector('img')).toBeNull();
    expect(said()).toContain("L'immagine della card non si può usare per un personaggio.");

    await show({ ...CARD, picture_state: 'unusable' });
    expect(checkbox()).toBeNull();
    expect(said()).toContain("La card ha un'immagine che non può diventare un ritratto");
  });

  it('says how much lore the card has, which is offered with the character', async () => {
    await show({ ...CARD, lore_entries: 12 });
    expect(said()).toContain('La card ha anche 12 voci di lore: potrai aggiungerle quando il personaggio è scritto.');
    await show(CARD);
    expect(said()).not.toContain('voci di lore');
  });

  it('says after a reload what is gone and how to have it back', async () => {
    const { picture, ...kept } = PICTURED;
    expect(picture).not.toBeNull();
    start.restore({ ...kept, original: CARD.text, usePicture: true }, null);
    await settle();
    expect(find<HTMLTextAreaElement>('textarea').value).toBe(CARD.text);
    const gone = 'della card resta solo il testo';
    expect(said()).toContain(gone);
    expect(button('Scegli di nuovo la card')).toBeDefined();

    start.restore({ ...kept, original: CARD.text, usePicture: false, picture_state: 'none', lore_entries: 1 }, null);
    await settle();
    expect(said()).toContain(gone);
    // A card that was only text lost nothing.
    start.restore({ ...kept, original: CARD.text, usePicture: false, picture_state: 'none' }, null);
    await settle();
    expect(said()).not.toContain(gone);
  });

  it('lets nothing change while a character is being written', async () => {
    await show(CARD);
    fixture.componentRef.setInput('disabled', true);
    await settle();
    expect(find<HTMLTextAreaElement>('textarea').disabled).toBe(true);
    expect([...root.querySelectorAll('button')].every((item) => item.disabled)).toBe(true);
  });
});
