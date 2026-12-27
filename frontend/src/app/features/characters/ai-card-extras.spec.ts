// T-CHR-30, the scenario and the lore that are saved after a character written from the card of another application: what
// is sent, that one can fail without the other, and for how long their outcome is remembered.
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { Character } from '../chats/chats.model';
import { SCENARIO_LIMITS } from '../scenarios/scenario.model';
import { AiCardExtras } from './ai-card-extras';
import { AiCardOrigin } from './ai-card.model';
import { DraftOpening } from './card.model';

const MIA = { id: 'c1', first_name: 'Mia', primary_language: 'en' } as unknown as Character;
const OPENING = {
  title: 'The night shift',
  description: 'Mia writes during her break.',
  setting: 'A bar.',
  opening_message: 'Still awake?',
};
const ORIGIN: AiCardOrigin = {
  name: 'Mia Rossi',
  first_name: 'Mia',
  shortened: false,
  pictureLeft: null,
  opening: OPENING,
  saveOpening: true,
  file: new File(['card'], 'Mia (2).png', { type: 'image/png' }),
  loreEntries: 3,
  addLore: true,
};
const LORE = { book: {}, report: { entries: 3, disabled: 1, left_out: 2 } };

describe('AiCardExtras (T-CHR-30)', () => {
  let backend: HttpTestingController;
  let extras: AiCardExtras;

  const arrive = (): Promise<unknown> => new Promise((resolve) => setTimeout(resolve));
  const scenario = (): TestRequest => backend.expectOne('/api/v1/scenarios');
  const lore = (id = 'c1'): TestRequest => backend.expectOne(`/api/v1/characters/${id}/lore/import`);
  const states = (): readonly (string | undefined)[] => [
    extras.current()?.scenario?.state,
    extras.current()?.lore?.state,
  ];
  function refuse(request: TestRequest, detail: string): void {
    request.flush({ code: 'CONFLICT', detail }, { status: 409, statusText: 'Conflict' });
  }

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting()] });
    backend = TestBed.inject(HttpTestingController);
    extras = TestBed.inject(AiCardExtras);
  });

  afterEach(() => backend.verify());

  it('saves the scenario for the character, in its language, and then the lore of the same file', async () => {
    const kept = extras.keep(MIA, ORIGIN);
    expect(states()).toEqual(['running', 'running']);
    const first = scenario();
    expect(first.request.body).toEqual({ ...OPENING, character_id: 'c1', language: 'en' });
    first.flush({ id: 's1' });
    await arrive();
    expect(states()).toEqual(['saved', 'running']);
    const second = lore();
    const file = (second.request.body as FormData).get('file') as File;
    // The name that the user gave the file stays on the PC.
    expect([file.name, file.size]).toEqual(['card', 4]);
    second.flush(LORE);
    await kept;
    expect(extras.current()?.lore).toEqual({ state: 'saved', result: LORE });
  });

  it('sends only what the user wants and the character can have', async () => {
    await extras.keep(MIA, { ...ORIGIN, saveOpening: false, addLore: false });
    await extras.keep(MIA, { ...ORIGIN, opening: null, addLore: false });
    // The name that was saved counts, not the one of the draft.
    await extras.keep({ ...MIA, first_name: 'Sofia' }, { ...ORIGIN, saveOpening: false });
    await extras.keep(MIA, { ...ORIGIN, saveOpening: false, file: null });
    expect(extras.current()).toBeNull();

    const kept = extras.keep(MIA, { ...ORIGIN, saveOpening: false });
    lore().flush(LORE);
    await kept;
    expect(states()).toEqual([undefined, 'saved']);
  });

  it('puts the name that was saved into the title, and leaves the other places to the chat', async () => {
    const opening = { ...OPENING, title: "{{char}}'s night shift", description: '{{char}} writes to {{user}}.' };
    const kept = extras.keep({ ...MIA, first_name: 'Sofia' }, { ...ORIGIN, opening, addLore: false });
    const request = scenario();
    expect(request.request.body).toMatchObject({ ...opening, title: "Sofia's night shift" });
    request.flush({ id: 's1' });
    await kept;

    // A name can be longer than its placeholder, and a scenario refuses a longer title.
    const wordy = { ...opening, title: '{{char}} '.repeat(20) };
    const long = extras.keep({ ...MIA, first_name: 'Maria Maddalena' }, { ...ORIGIN, opening: wordy, addLore: false });
    const cut = scenario();
    expect((cut.request.body as DraftOpening).title).toHaveLength(SCENARIO_LIMITS.title);
    cut.flush({ id: 's2' });
    await long;
  });

  it('adds the lore when the scenario fails, and tries again only what failed', async () => {
    const kept = extras.keep(MIA, ORIGIN);
    refuse(scenario(), 'Riprova tra poco.');
    await arrive();
    // While the lore is on its way nothing starts again.
    await extras.retry();
    lore().flush(LORE);
    await kept;
    expect(states()).toEqual(['failed', 'saved']);
    expect(extras.current()?.scenario).toMatchObject({ failure: { detail: 'Riprova tra poco.' } });

    const again = extras.retry();
    expect(states()).toEqual(['running', 'saved']);
    scenario().flush({ id: 's1' });
    await again;
    expect(states()).toEqual(['saved', 'saved']);
  });

  it('keeps the scenario when the lore fails, and can send the file again', async () => {
    const kept = extras.keep(MIA, ORIGIN);
    scenario().flush({ id: 's1' });
    await arrive();
    refuse(lore(), 'Il libro ha già delle voci.');
    await kept;
    expect(states()).toEqual(['saved', 'failed']);
    const again = extras.retry();
    lore().flush(LORE);
    await again;
    expect(states()).toEqual(['saved', 'saved']);
  });

  it('forgets an outcome once it was told, but not while something runs', async () => {
    const kept = extras.keep(MIA, { ...ORIGIN, saveOpening: false });
    extras.forget('c1');
    expect(states()).toEqual([undefined, 'running']);
    lore().flush(LORE);
    await kept;
    extras.forget('c2');
    expect(states()).toEqual([undefined, 'saved']);
    extras.forget('c1');
    expect(extras.current()).toBeNull();
  });

  it('does not tell of one character what became of another', async () => {
    const slow = extras.keep(MIA, { ...ORIGIN, saveOpening: false });
    const late = lore();
    const next = extras.keep({ ...MIA, id: 'c2' }, { ...ORIGIN, saveOpening: false });
    refuse(late, 'Il libro ha già delle voci.');
    await slow;
    expect([extras.current()?.character.id, extras.current()?.lore?.state]).toEqual(['c2', 'running']);
    lore('c2').flush(LORE);
    await next;
    expect(extras.current()?.lore?.state).toBe('saved');
  });
});
