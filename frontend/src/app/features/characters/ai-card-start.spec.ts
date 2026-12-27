// T-CHR-30, the card that a new character starts from: which file counts, when its picture can be chosen, and what the
// character in the form was written from.
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { AiCardStart } from './ai-card-start';
import { AiCardReading } from './ai-card.model';
import { DraftOpening, DraftResult } from './card.model';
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
const FILE = new File(['x'], 'Mia (2).png', { type: 'image/png' });
const OPENING: DraftOpening = {
  title: 'Il turno di notte',
  description: '{{char}} scrive durante la pausa.',
  setting: '',
  opening_message: 'Sei ancora sveglio?',
};

/** The answer of the model with a character called `first_name`; only a draft from a card has `card_shortened`. */
function drafted(first_name: string, extra: Partial<DraftResult> = {}): DraftResult {
  return { card: { identity: { first_name } }, ...extra } as unknown as DraftResult;
}

describe('AiCardStart (T-CHR-30)', () => {
  let backend: HttpTestingController;
  let start: AiCardStart;
  let revoked: ReturnType<typeof vi.fn>;

  const arrive = (): Promise<unknown> => new Promise((resolve) => setTimeout(resolve));
  const sent = (): TestRequest => backend.expectOne('/api/v1/characters/ai-card');
  const look = (method: 'GET' | 'POST'): TestRequest =>
    backend.expectOne((r) => r.method === method && r.url === '/api/v1/look');

  /** Picks a file that the server reads as `reading`. */
  function pick(reading: AiCardReading): Promise<boolean> {
    const read = start.read(FILE);
    sent().flush(reading);
    return read;
  }

  beforeEach(() => {
    let pictures = 0;
    revoked = vi.fn();
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: () => `blob:${++pictures}` });
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: revoked });
    TestBed.configureTestingModule({ providers: [AiCardStart, provideApi(), provideHttpClientTesting()] });
    backend = TestBed.inject(HttpTestingController);
    start = TestBed.inject(AiCardStart);
  });

  afterEach(() => backend.verify());

  it('sends the file without its name, and the last one picked wins', async () => {
    const first = start.read(FILE);
    expect(start.reading()).toBe(true);
    const slow = sent();
    expect(((slow.request.body as FormData).get('file') as File).name).toBe('card');
    expect(await pick(CARD)).toBe(true);
    slow.flush({ ...CARD, name: 'Luna' });
    expect(await first).toBe(false);

    const { picture, ...kept } = CARD;
    expect(picture).toBeNull();
    expect(start.card()).toEqual({ ...kept, original: CARD.text, usePicture: false });
    expect([start.file(), start.reading(), start.failure()]).toEqual([FILE, false, null]);
  });

  it('keeps the card that is here when another file is refused, and says why until one is read', async () => {
    await pick(CARD);
    start.setText('Name: Mia');
    const refused = start.read(FILE);
    const detail = 'Questo file non è una character card.';
    sent().flush({ code: 'IMPORT_INVALID', detail }, { status: 422, statusText: 'Unprocessable Content' });
    expect(await refused).toBe(false);
    expect([start.failure()?.detail, start.card()?.text, start.reading()]).toEqual([detail, 'Name: Mia', false]);
    // One card was read. The correction and the refused file are no other card.
    expect(start.changes()).toBe(1);

    await pick({ ...CARD, name: 'Luna', text: 'Name: Luna' });
    expect([start.failure(), start.card()?.text]).toEqual([null, 'Name: Luna']);
  });

  it('forgets a card that was taken off, also while its file is being read', async () => {
    const read = start.read(FILE);
    const late = sent();
    start.remove();
    expect(start.reading()).toBe(false);
    late.flush(CARD);
    expect(await read).toBe(false);
    expect(start.changes()).toBe(1);
    expect([start.card(), start.file(), start.failure()]).toEqual([null, null, null]);
  });

  it('has the picture looked at before anybody can choose it', async () => {
    await pick(PICTURED);
    expect(start.picture()).toMatchObject({ url: 'blob:1', state: 'checking', look: null });
    expect(start.picture()?.file.type).toBe('image/png');
    look('GET').flush({ state: 'ready' });
    await arrive();
    const asked = look('POST');
    const body = asked.request.body as FormData;
    expect([(body.get('picture') as File).size, body.get('language')]).toEqual([5, 'it']);
    asked.flush(LOOK);
    await arrive();
    expect(start.picture()).toMatchObject({ state: 'checked', look: LOOK });

    start.remove();
    expect(start.picture()).toBeNull();
    expect(revoked).toHaveBeenCalledWith('blob:1');
  });

  it('says what became of the check when it gives no look', async () => {
    await pick(PICTURED);
    look('GET').flush({ state: 'ready' });
    await arrive();
    look('POST').flush({ people: 'none', fields: [], visual: {} });
    await arrive();
    expect(start.picture()).toMatchObject({ state: 'checked', look: null });

    await pick(PICTURED);
    look('GET').flush({ state: 'ready' });
    await arrive();
    look('POST').flush({ code: 'LOOK_PICTURE_REFUSED' }, { status: 422, statusText: 'Unprocessable Content' });
    await arrive();
    expect(start.picture()?.state).toBe('refused');

    // The model is optional, so without it the picture can still be chosen, and the panel says that nobody looked.
    await pick(PICTURED);
    look('GET').flush({ state: 'missing' });
    await arrive();
    backend.expectNone('/api/v1/look');
    expect(start.picture()?.state).toBe('unchecked');

    await pick(PICTURED);
    look('GET').error(new ProgressEvent('error'));
    await arrive();
    expect(start.picture()?.state).toBe('unchecked');
  });

  it('does not take the check of one picture for that of the next', async () => {
    await pick(PICTURED);
    look('GET').flush({ state: 'ready' });
    await arrive();
    const first = look('POST');
    await pick(PICTURED);
    first.flush({ code: 'LOOK_PICTURE_REFUSED' }, { status: 422, statusText: 'Unprocessable Content' });
    await arrive();
    expect(start.picture()).toMatchObject({ url: 'blob:2', state: 'checking' });
    look('GET').flush({ state: 'unavailable' });
    await arrive();
    expect(start.picture()?.state).toBe('unchecked');
  });

  it('gives the picture only to a character with the name of the card, and only when it was chosen', async () => {
    await pick(PICTURED);
    look('GET').flush({ state: 'missing' });
    await arrive();
    expect(start.takeDraft(drafted('Mia', { card_shortened: false }))).toBeNull();
    expect(start.origin()).toMatchObject({ name: 'Mia Rossi', first_name: 'Mia', shortened: false, pictureLeft: null });

    start.usePicture(true);
    expect(start.takeDraft(drafted('Mia', { card_shortened: false }))).toBe(start.picture()?.file);
    expect(start.origin()?.pictureLeft).toBeNull();

    expect(start.takeDraft(drafted('Sofia', { card_shortened: true }))).toBeNull();
    expect(start.origin()).toMatchObject({ shortened: true, pictureLeft: 'otherName' });

    // A character written from a description has nothing of the card that is still at the question.
    expect(start.takeDraft(drafted('Mia'))).toBeNull();
    expect(start.origin()).toBeNull();
  });

  it('remembers the scenario and the lore of the file that the character was written from', async () => {
    await pick({ ...CARD, lore_entries: 3 });
    start.takeDraft(drafted('Mia', { card_shortened: false, opening: OPENING }));
    // The scenario is kept unless the user says no, the lore only after a yes.
    expect(start.origin()).toMatchObject({ opening: OPENING, saveOpening: true, loreEntries: 3, addLore: false });
    start.saveOpening(false);
    start.addLore(true);
    expect(start.origin()).toMatchObject({ saveOpening: false, addLore: true });

    // Another file at the question is for the next character.
    const next = start.read(new File(['y'], 'Luna.json', { type: 'application/json' }));
    sent().flush({ ...CARD, name: 'Luna', first_name: 'Luna' });
    await next;
    expect(start.file()?.name).toBe('Luna.json');
    expect(start.origin()?.file).toBe(FILE);
    start.remove();
    expect(start.origin()?.file).toBe(FILE);

    start.clear();
    expect(start.origin()).toBeNull();
  });

  it('goes on after a reload with the corrected text, which the same file does not replace', async () => {
    const { picture, ...kept } = PICTURED;
    expect(picture).not.toBeNull();
    start.restore({ ...kept, text: 'Name: Mia\n\nCorretto.', original: CARD.text, usePicture: true }, null);
    expect(start.takeDraft(drafted('Mia', { card_shortened: false }))).toBeNull();
    expect(start.origin()).toMatchObject({ pictureLeft: 'gone', opening: null, file: null });

    await pick(CARD);
    expect(start.card()).toMatchObject({ text: 'Name: Mia\n\nCorretto.', usePicture: false });
    // Picked again on purpose, the file gives its own text.
    await pick(CARD);
    expect(start.card()?.text).toBe(CARD.text);
  });
});
