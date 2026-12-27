// The "Nuova conversazione" dialog: the switch **Memoria condivisa**, off at every opening, the other characters of a
// group, the worlds of the chat, what a start sends, and the style of the pictures of a character made in its short form.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { LoreBook, LoreLink } from '../lore/lore.model';
import { Persona } from '../personas/persona.model';
import { Scenario } from '../scenarios/scenario.model';
import { Character } from './chats.model';
import { ChatsStore } from './chats-store';
import { NewChatDialog } from './new-chat-dialog';

const CHARACTER: Character = {
  id: 'c1',
  first_name: 'Alba',
  last_name: null,
  full_name: 'Alba',
  age: 30,
  grammatical_gender: 'femminile',
  primary_language: 'it',
  status: 'active',
  created_at: '2026-12-24T10:00:00.000Z',
  updated_at: '2026-12-24T10:00:00.000Z',
};

const PERSONA: Persona = {
  id: 'p1',
  name: 'Marco Rossi',
  grammatical_gender: 'maschile',
  age: 32,
  appearance: '',
  about: '',
  is_default: true,
  status: 'active',
  conversation_count: 0,
  created_at: '2026-12-24T10:00:00.000Z',
  updated_at: '2026-12-24T10:00:00.000Z',
};

const DARIO: Character = { ...CHARACTER, id: 'c2', first_name: 'Dario', full_name: 'Dario Conti' };
const CHIARA: Character = { ...CHARACTER, id: 'c3', first_name: 'Chiara', full_name: 'Chiara' };

const [ALDARA, BRUME, CENERE] = (['Aldara', 'Brume', 'Cenere'] as const).map(
  (name): LoreBook => ({
    id: `w-${name}`,
    kind: 'world',
    character_id: null,
    name,
    description: '',
    scan_depth: 4,
    token_budget: null,
    status: 'active',
    entry_count: 1,
    created_at: '2026-12-26T10:00:00.000Z',
    updated_at: '2026-12-26T10:00:00.000Z',
  }),
) as [LoreBook, LoreBook, LoreBook];

const isStart = (request: { method: string; url: string }): boolean =>
  request.method === 'POST' && request.url === '/api/v1/conversations';
const isRead =
  (path: string) =>
  (request: { method: string; url: string }): boolean =>
    request.method === 'GET' && request.url === `/api/v1/${path}`;

describe('NewChatDialog', () => {
  const original = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };
  let fixture: ComponentFixture<NewChatDialog>;
  let backend: HttpTestingController;
  let root: HTMLElement;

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
    HTMLDialogElement.prototype.showModal = original.showModal;
    HTMLDialogElement.prototype.close = original.close;
  });

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting(), provideRouter([])] });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(NewChatDialog);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
  });

  afterEach(() => {
    sessionStorage.clear();
    backend.verify();
  });

  /** Lets the pending promises finish (a macrotask flushes the chain of a request) and renders. */
  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  const dialog = (): HTMLDialogElement => root.querySelector('dialog') as HTMLDialogElement;
  const share = (): HTMLInputElement => dialog().querySelector('input[role="switch"]') as HTMLInputElement;
  const textOf = (id: string | null): string | undefined =>
    dialog().querySelector(`#${id ?? 'none'}`)?.textContent?.trim();

  const select = (id: string): HTMLSelectElement | null => dialog().querySelector(`select#new-chat-${id}`);
  const choose = async (id: string, value: string): Promise<void> => {
    const field = select(id) as HTMLSelectElement;
    field.value = value;
    field.dispatchEvent(new Event('change', { bubbles: true }));
    await settle();
  };
  const pressStart = (): void =>
    [...dialog().querySelectorAll<HTMLButtonElement>('button')]
      .find((item) => item.textContent?.trim() === 'Inizia conversazione')
      ?.click();

  /** The checkboxes of **Insieme a**, by the full name of their character. */
  const others = (): Map<string | undefined, HTMLInputElement> =>
    new Map(
      [...dialog().querySelectorAll<HTMLInputElement>('lyr-character-picker input[type="checkbox"]')].map((box) => [
        textOf(box.getAttribute('aria-labelledby')),
        box,
      ]),
    );
  const chosenOthers = (): (string | undefined)[] =>
    [...others()].filter(([, box]) => box.checked).map(([name]) => name);
  const pressOther = async (name: string): Promise<void> => {
    others().get(name)?.click();
    await settle();
  };
  const whoAnswers = (): string | undefined => dialog().querySelector('.answers')?.textContent?.trim();

  const worldsGroup = (): HTMLElement | null => dialog().querySelector('lyr-world-picker [role="group"]');
  const chosenWorlds = (): (string | undefined)[] =>
    [...(worldsGroup()?.querySelectorAll('[aria-pressed="true"]') ?? [])].map((item) => item.textContent?.trim());
  const pressWorld = async (name: string): Promise<void> => {
    [...(worldsGroup()?.querySelectorAll('button') ?? [])].find((item) => item.textContent?.trim() === name)?.click();
    await settle();
  };

  /** Opens the dialog and answers its reads. `linked` are the characters that the world of `from` is linked to. */
  async function open(
    characters: readonly Character[] = [CHARACTER],
    scenarios: readonly Partial<Scenario>[] = [],
    worlds: readonly LoreBook[] = [],
    from: { scenarioId?: string; worldId?: string } = {},
    linked: readonly string[] = [],
  ): Promise<void> {
    const opening = fixture.componentInstance.open(from);
    backend.expectOne(isRead('characters')).flush({ items: characters });
    backend.expectOne(isRead('scenarios')).flush({ items: scenarios });
    backend.expectOne(isRead('personas')).flush({ items: [PERSONA] });
    backend.expectOne(isRead('lore/worlds')).flush({ items: worlds });
    if (from.worldId !== undefined) {
      const items: Partial<LoreLink>[] = [{ character_id: null }, ...linked.map((id) => ({ character_id: id }))];
      backend.expectOne(isRead(`lore/books/${from.worldId}/links`)).flush({ items });
    }
    await opening;
    await settle();
  }

  /** Presses **Inizia conversazione**, lets the server accept, and returns the body it received. */
  async function start(): Promise<unknown> {
    pressStart();
    const request = backend.expectOne(isStart);
    request.flush({ id: 'k1' });
    await settle();
    backend.expectOne(isRead('conversations')).flush({ items: [] });
    await settle();
    return request.request.body;
  }

  it('starts a chat with shared memory only when its switch is on, and opens with the switch off', async () => {
    await open();
    expect(textOf(share().getAttribute('aria-labelledby'))).toBe('Memoria condivisa');
    expect(textOf(share().getAttribute('aria-describedby'))).toContain('usano i ricordi l\'una dell\'altra');
    expect(share().checked).toBe(false);

    share().click();
    await settle();
    expect(share().checked).toBe(true);
    expect(dialog().querySelector('lyr-character-picker')).toBeNull();
    expect(await start()).toEqual({
      character_id: 'c1',
      other_character_ids: [],
      language: null,
      scenario_id: null,
      world_ids: [],
      persona_id: 'p1',
      persona_note: null,
      shares_memory: true,
    });
    expect(dialog().open).toBe(false);

    await open();
    expect(share().checked).toBe(false);
    expect(await start()).toMatchObject({ character_id: 'c1', shares_memory: false });
  });

  it('makes a group with a second character, and shows why one is refused (T-GRP-10)', async () => {
    await open([CHARACTER, DARIO]);
    expect([...others().keys()]).toEqual(['Dario Conti']);
    expect(whoAnswers()).toBe('');
    await pressOther('Dario Conti');
    expect(whoAnswers()).toBe('Rispondono tutti e due, o solo chi chiami per nome.');
    await pressOther('Dario Conti');
    expect(whoAnswers()).toBe('');

    // The same character is never in the chat twice: one of the others that becomes the first leaves them.
    await pressOther('Dario Conti');
    await choose('character', 'c2');
    expect([...others().keys()]).toEqual(['Alba']);
    expect(chosenOthers()).toEqual([]);
    await pressOther('Alba');

    pressStart();
    const refusal = { code: 'VALIDATION_ERROR', detail: 'In un gruppo ognuno deve avere un nome diverso.' };
    backend.expectOne(isStart).flush(refusal, { status: 422, statusText: 'Unprocessable Content' });
    await settle();
    expect(dialog().open).toBe(true);
    expect(dialog().querySelector('[role="alert"]')?.textContent?.trim()).toBe(refusal.detail);

    expect(await start()).toMatchObject({ character_id: 'c2', other_character_ids: ['c1'], scenario_id: null });
    expect(dialog().open).toBe(false);
  });

  it('makes a larger group in the order of the choice, and says who will answer (T-GRP-21)', async () => {
    const marco: Character = { ...CHARACTER, id: 'c4', first_name: 'Marco', full_name: 'Marco Blu' };
    const otherAlba: Character = { ...CHARACTER, id: 'c5', full_name: 'Alba Neri' };
    await open([CHARACTER, DARIO, CHIARA, marco, otherAlba]);
    // The names of the first character and of the user are taken.
    const refused = [...others()].filter(([, box]) => box.disabled).map(([name]) => name);
    expect(refused).toEqual(['Marco Blu', 'Alba Neri']);

    await pressOther('Chiara');
    await pressOther('Dario Conti');
    expect(whoAnswers()).toContain('A ogni messaggio rispondono in due');
    expect(await start()).toMatchObject({ character_id: 'c1', other_character_ids: ['c3', 'c2'], scenario_id: null });

    // The next chat starts with nobody else, and the others stay when only the first one changes.
    await open([CHARACTER, DARIO, CHIARA]);
    expect(chosenOthers()).toEqual([]);
    await pressOther('Chiara');
    await choose('character', 'c2');
    expect(chosenOthers()).toEqual(['Chiara']);
    expect(await start()).toMatchObject({ character_id: 'c2', other_character_ids: ['c3'] });
  });

  it('offers a group the scenarios for anybody and those for one of its characters (T-GRP-21)', async () => {
    const only = { pioggia: null, treno: 'c1', mare: 'c2', neve: 'c3' };
    const scenarios = Object.entries(only).map(
      ([id, character]): Partial<Scenario> => ({ id, title: id, character_id: character, persona_id: null }),
    );
    const offered = (): string[] => [...(select('scenario')?.options ?? [])].map(({ value }) => value);
    await open([CHARACTER, DARIO, CHIARA], scenarios);
    expect(offered()).toEqual(['', 'pioggia', 'treno']);
    await pressOther('Dario Conti');
    expect(offered()).toEqual(['', 'pioggia', 'treno', 'mare']);

    // It stays while its character is in the group, in any place.
    await choose('scenario', 'mare');
    await pressOther('Chiara');
    expect(select('scenario')?.value).toBe('mare');
    await choose('character', 'c2');
    expect(offered()).toEqual(['', 'pioggia', 'mare', 'neve']);
    expect(select('scenario')?.value).toBe('mare');
    expect(await start()).toMatchObject({ character_id: 'c2', other_character_ids: ['c3'], scenario_id: 'mare' });

    // It leaves with its character, and does not come back with it.
    await open([CHARACTER, DARIO, CHIARA], scenarios);
    await pressOther('Dario Conti');
    await choose('scenario', 'mare');
    await pressOther('Dario Conti');
    expect(select('scenario')?.value).toBe('');
    await pressOther('Dario Conti');
    expect(offered()).toContain('mare');
    expect(select('scenario')?.value).toBe('');
    expect(await start()).toMatchObject({ other_character_ids: ['c2'], scenario_id: null });
  });

  it('links the chosen worlds to the new chat, a group too, and works without any world (T-LOR-11)', async () => {
    await open([CHARACTER, DARIO], [], [ALDARA, BRUME, CENERE]);
    expect(textOf(worldsGroup()?.getAttribute('aria-labelledby') ?? null)).toBe('Mondi');
    expect(textOf(worldsGroup()?.getAttribute('aria-describedby') ?? null)).toContain('solo per questa conversazione');
    expect(chosenWorlds()).toEqual([]);

    await pressWorld('Cenere');
    await pressWorld('Brume');
    await pressWorld('Aldara');
    await pressWorld('Brume');
    expect(chosenWorlds()).toEqual(['Aldara', 'Cenere']);
    await pressOther('Dario Conti');
    expect(await start()).toMatchObject({ other_character_ids: ['c2'], world_ids: [CENERE.id, ALDARA.id] });

    await open([CHARACTER], [], [ALDARA]);
    expect(chosenWorlds()).toEqual([]);

    // Worlds that cannot be read, and none at all, leave the choice out and nothing else.
    const opening = fixture.componentInstance.open();
    backend.expectOne(isRead('characters')).flush({ items: [CHARACTER] });
    backend.expectOne(isRead('scenarios')).flush({ items: [] });
    backend.expectOne(isRead('personas')).flush({ items: [PERSONA] });
    backend.expectOne(isRead('lore/worlds')).flush(null, { status: 500, statusText: 'Internal Server Error' });
    await opening;
    await settle();
    expect(worldsGroup()).toBeNull();
    expect(dialog().querySelector('[role="alert"]')).toBeNull();
    expect(await start()).toMatchObject({ world_ids: [] });
  });

  it('opens from a world with it chosen and with a character that reads it (T-LOR-11)', async () => {
    await open([CHARACTER, DARIO], [], [ALDARA, BRUME], { worldId: BRUME.id }, ['archived', 'c2']);
    expect(select('character')?.value).toBe('c2');
    expect(chosenWorlds()).toEqual(['Brume']);

    // The world stays with another character, which does not bring it.
    await choose('character', 'c1');
    expect(chosenWorlds()).toEqual(['Brume']);
    expect(await start()).toMatchObject({ character_id: 'c1', world_ids: [BRUME.id] });

    // A world that is not active any more is not chosen, and one that no character reads chooses the first of them.
    await open([CHARACTER, DARIO], [], [ALDARA], { worldId: BRUME.id });
    expect(select('character')?.value).toBe('c1');
    expect(chosenWorlds()).toEqual([]);
  });

  it('chooses the world that filters the list, and not when it opens from a scenario (T-LOR-11)', async () => {
    const store = TestBed.inject(ChatsStore);
    const reading = store.loadWorlds();
    backend.expectOne(isRead('lore/worlds')).flush({ items: [ALDARA, BRUME] });
    await reading;
    const filtering = store.showWorld(ALDARA.id);
    backend.expectOne(isRead('conversations')).flush({ items: [] });
    await filtering;

    await open([CHARACTER], [], [ALDARA, BRUME]);
    expect(chosenWorlds()).toEqual(['Aldara']);
    const rain: Partial<Scenario> = { id: 's1', title: 'Pioggia', character_id: null, persona_id: null };
    await open([CHARACTER], [rain], [ALDARA, BRUME], { scenarioId: 's1' });
    expect(select('scenario')?.value).toBe('s1');
    expect(chosenWorlds()).toEqual([]);
  });

  it('sends the style chosen for the pictures of a new character, anime unless the user picks the other', async () => {
    const press = async (text: string): Promise<void> => {
      [...dialog().querySelectorAll<HTMLButtonElement>('button')].find((item) => item.textContent?.trim() === text)?.click();
      await settle();
    };
    const fill = (id: string, value: string): void => {
      const field = dialog().querySelector(`#${id}`) as HTMLInputElement;
      field.value = value;
      field.dispatchEvent(new Event('input', { bubbles: true }));
    };
    const create = async (): Promise<unknown> => {
      fill('character-first-name', 'Alba');
      fill('character-age', '30');
      await settle();
      await press('Salva personaggio');
      const request = backend.expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters');
      request.flush(CHARACTER);
      await settle();
      return request.request.body;
    };
    await open();
    await press('Nuovo personaggio');
    expect(await create()).toMatchObject({ first_name: 'Alba', visual: { render_style: 'anime' } });

    await press('Nuovo personaggio');
    await press('Realistico');
    // The choice asks which image models are in place; none is named here, so it adds no line.
    backend.expectOne(isRead('settings/models')).flush({ active: { realistic_image: 'foto' }, image: [] });
    await settle();
    expect(await create()).toMatchObject({ visual: { render_style: 'realistic' } });

    // The next form starts from anime again.
    await press('Nuovo personaggio');
    const pressed = [...dialog().querySelectorAll('[aria-pressed="true"]')].map((item) => item.textContent?.trim());
    expect(pressed).toEqual(['Anime']);
  });
});
