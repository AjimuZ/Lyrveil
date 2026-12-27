import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { Announcer } from '../../core/shell/announcer';
import { fold } from '../../core/text/fold';
import { Character, Conversation } from '../chats/chats.model';
import { UnreadTotal } from '../chats/unread-total';
import { CharactersScreen, matchesCharacter } from './characters-screen';

function character(id: string, overrides: Partial<Character> = {}): Character {
  return {
    id,
    first_name: `Nome ${id}`,
    last_name: null,
    full_name: `Nome ${id}`,
    age: 30,
    grammatical_gender: 'femminile',
    primary_language: 'it',
    status: 'active',
    created_at: '2026-12-16T10:00:00.000Z',
    updated_at: '2026-12-16T10:00:00.000Z',
    occupation: null,
    avatar_url: null,
    ...overrides,
  };
}

function conversation(id: string, characterId: string): Partial<Conversation> {
  return { id, character_id: characterId, character_name: 'Nerea', title: 'Nerea', status: 'active' };
}

const NEREA = character('c1', {
  first_name: 'Nerea',
  full_name: 'Nerea',
  age: 29,
  occupation: 'Fotografa',
  avatar_url: '/media/assets/a1/thumbnail',
});
const MARCO = character('c2', { first_name: 'Marco', full_name: 'Marco Bellè', age: 41 });

const LIST_URL = '/api/v1/characters';
const isList = (request: { url: string; method: string }) => request.method === 'GET' && request.url === LIST_URL;

describe('character search', () => {
  it('looks in the name, the age and the job, without case and accents', () => {
    expect(matchesCharacter(MARCO, fold('belle'), '41 anni')).toBe(true);
    expect(matchesCharacter(NEREA, fold('29 anni'), '29 anni')).toBe(true);
    expect(matchesCharacter(NEREA, fold('29 years'), '29 anni')).toBe(false);
    expect(matchesCharacter(NEREA, fold('FOTO'), '29 anni')).toBe(true);
    expect(matchesCharacter(MARCO, fold('foto'), '41 anni')).toBe(false);
    expect(matchesCharacter(MARCO, '', '41 anni')).toBe(true);
  });
});

describe('CharactersScreen', () => {
  const originalDialog = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };
  let backend: HttpTestingController;
  let fixture: ComponentFixture<CharactersScreen>;
  let root: HTMLElement;
  let router: Router;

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

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  const text = (): string => (root.textContent ?? '').replace(/\s+/g, ' ');
  const cards = (): HTMLLIElement[] => [...root.querySelectorAll<HTMLLIElement>('ul[aria-label="Personaggi"] > li')];
  const names = (): string[] =>
    cards().map((card) => card.querySelector('.open')?.firstChild?.textContent?.trim() ?? '');

  function button(label: string, scope: ParentNode = root): HTMLButtonElement {
    const found = [...scope.querySelectorAll<HTMLButtonElement>('button')].find((item) =>
      (item.textContent ?? '').replace(/\s+/g, ' ').includes(label),
    );
    if (found === undefined) {
      throw new Error(`no button says ${label}`);
    }
    return found;
  }

  function searchField(): HTMLInputElement {
    const field = root.querySelector<HTMLInputElement>('#character-search');
    if (field === null) {
      throw new Error('no search field');
    }
    return field;
  }

  /** Starts the screen and answers its first read with `items`, or with `answer` when given. */
  async function open(items: readonly Character[], answer?: (request: TestRequest) => void): Promise<void> {
    fixture = TestBed.createComponent(CharactersScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    const request = backend.expectOne(isList);
    expect(request.request.params.get('status')).toBe('active');
    (answer ?? ((pending) => pending.flush({ items })))(request);
    await settle();
  }

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting(), provideRouter([])] });
    backend = TestBed.inject(HttpTestingController);
    router = TestBed.inject(Router);
  });

  afterEach(() => {
    fixture.destroy();
    backend.verify();
  });

  it('shows a skeleton while the list loads', () => {
    fixture = TestBed.createComponent(CharactersScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    expect(root.querySelector('ob-skeleton')?.textContent).toContain('Caricamento dei personaggi…');
    backend.expectOne(isList).flush({ items: [] });
  });

  it('draws a card per character with the avatar or the initial, the age and the job when it has one', async () => {
    await open([NEREA, MARCO]);
    expect(root.querySelector('h1')?.textContent?.trim()).toBe('Personaggi');
    expect(names()).toEqual(['Nerea', 'Marco Bellè']);

    const [nerea, marco] = cards();
    expect(nerea?.querySelector('ob-avatar img')?.getAttribute('src')).toBe('/media/assets/a1/thumbnail');
    expect(nerea?.querySelector('.cover img')?.getAttribute('alt')).toBe('');
    expect(nerea?.querySelector('.desc')?.textContent?.replace(/\s+/g, ' ').trim()).toBe('29 anni · , Fotografa');
    expect(marco?.querySelector('ob-avatar img')).toBeNull();
    expect(marco?.querySelector('ob-avatar')?.textContent?.trim()).toBe('M');
    expect(marco?.querySelector('.cover img')).toBeNull();
    expect(marco?.querySelector('.desc')?.textContent?.trim()).toBe('41 anni');

    const profile = nerea?.querySelector<HTMLAnchorElement>('h2 a.open');
    expect(profile?.getAttribute('href')).toBe('/characters/c1');
    expect(profile?.textContent?.replace(/\s+/g, ' ').trim()).toBe('Nerea');
    const hint = root.querySelector(`#${profile?.getAttribute('aria-describedby') ?? 'none'}`);
    expect(hint?.textContent?.trim()).toBe('Apri il profilo');
    expect(button('Chatta', nerea).textContent?.replace(/\s+/g, ' ').trim()).toBe('Chatta con Nerea');
  });

  it('links Nuovo personaggio to the Creator and offers Importa un personaggio, once per width', async () => {
    await open([NEREA]);
    const creators = [...root.querySelectorAll<HTMLAnchorElement>('a[href="/characters/new"]')];
    expect(creators.map((link) => link.classList.contains('ob-only-phone'))).toEqual([false, true]);
    expect(creators[1]?.getAttribute('aria-label')).toBe('Nuovo personaggio');
    const imports = [...root.querySelectorAll('button')].filter(
      (item) =>
        item.textContent?.includes('Importa un personaggio') || item.getAttribute('aria-label') === 'Importa un personaggio',
    );
    expect(imports.map((item) => item.classList.contains('ob-only-phone'))).toEqual([false, true]);
  });

  it('opens the newest active chat of the character with Chatta', async () => {
    const navigate = vi.spyOn(router, 'navigate').mockResolvedValue(true);
    await open([NEREA]);
    button('Chatta').click();
    const read = await vi.waitFor(() => backend.expectOne((request) => request.url === '/api/v1/conversations'));
    expect(read.request.method).toBe('GET');
    expect(read.request.params.get('character_id')).toBe('c1');
    read.flush({ items: [conversation('k2', 'c1'), conversation('k1', 'c1')] });
    await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith(['/chats', 'k2']));
    backend.expectNone((request) => request.method === 'POST');
  });

  it('starts a chat with Chatta when the character has none, and shows a refusal', async () => {
    const navigate = vi.spyOn(router, 'navigate').mockResolvedValue(true);
    await open([NEREA]);
    button('Chatta').click();
    (await vi.waitFor(() => backend.expectOne('/api/v1/conversations?character_id=c1'))).flush({ items: [] });
    const start = await vi.waitFor(() =>
      backend.expectOne((request) => request.method === 'POST' && request.url === '/api/v1/conversations'),
    );
    expect(start.request.body).toEqual({ character_id: 'c1', language: null });
    const counted = vi.spyOn(TestBed.inject(UnreadTotal), 'changed');
    start.flush(conversation('k9', 'c1'));
    await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith(['/chats', 'k9']));
    expect(counted).toHaveBeenCalledOnce();

    button('Chatta').click();
    (await vi.waitFor(() => backend.expectOne('/api/v1/conversations?character_id=c1'))).flush(
      { code: 'NOT_FOUND', detail: 'Il personaggio non esiste.' },
      { status: 404, statusText: 'Not Found' },
    );
    await settle();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('Il personaggio non esiste.');
  });

  it('filters by name, age and job ignoring case and accents, says when none match, and clears with Esc', async () => {
    const announcer = TestBed.inject(Announcer);
    const announce = vi.spyOn(announcer, 'announce');
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    try {
      fixture = TestBed.createComponent(CharactersScreen);
      root = fixture.nativeElement as HTMLElement;
      fixture.detectChanges();
      backend.expectOne(isList).flush({ items: [NEREA, MARCO] });
      await vi.runAllTimersAsync();
      fixture.detectChanges();

      const field = searchField();
      expect(field.placeholder).toBe('Cerca un personaggio…');
      expect(root.querySelector('label[for="character-search"]')?.textContent).toBe('Cerca tra i personaggi');

      field.value = 'BELLE';
      field.dispatchEvent(new Event('input'));
      fixture.detectChanges();
      expect(names()).toEqual(['Marco Bellè']);
      await vi.advanceTimersByTimeAsync(400);
      expect(announce).toHaveBeenLastCalledWith('1 personaggio');

      field.value = 'fotografa';
      field.dispatchEvent(new Event('input'));
      fixture.detectChanges();
      expect(names()).toEqual(['Nerea']);

      field.value = 'astronauta';
      field.dispatchEvent(new Event('input'));
      fixture.detectChanges();
      expect(cards()).toHaveLength(0);
      const empty = root.querySelector('ob-empty-state')?.textContent;
      expect(empty).toContain('Nessun personaggio corrisponde alla ricerca.');
      await vi.advanceTimersByTimeAsync(400);
      expect(announce).toHaveBeenLastCalledWith('Nessun personaggio corrisponde alla ricerca.');

      const escape = new KeyboardEvent('keydown', { key: 'Escape', cancelable: true });
      field.dispatchEvent(escape);
      fixture.detectChanges();
      expect(escape.defaultPrevented).toBe(true);
      expect(field.value).toBe('');
      expect(names()).toEqual(['Nerea', 'Marco Bellè']);
    } finally {
      vi.useRealTimers();
    }
  });

  it('lists the archived characters without Chatta', async () => {
    await open([NEREA]);
    const archived = button('Archiviati');
    expect(archived.getAttribute('aria-pressed')).toBe('false');
    archived.click();
    fixture.detectChanges();
    const request = backend.expectOne(isList);
    expect(request.request.params.get('status')).toBe('archived');
    request.flush({ items: [character('c3', { full_name: 'Livia', status: 'archived' })] });
    await settle();
    expect(archived.getAttribute('aria-pressed')).toBe('true');
    expect(names()).toEqual(['Livia']);
    expect(text()).not.toContain('Chatta');
    expect(cards()[0]?.querySelector('button[aria-label="Elimina Livia"]')).not.toBeNull();
  });

  describe('the x on a card', () => {
    const isPurge = (request: { method: string; url: string }): boolean =>
      request.method === 'POST' && request.url === '/api/v1/characters/c1/purge';
    const dialog = (): HTMLDialogElement => root.querySelector('lyr-delete-character-dialog dialog') as HTMLDialogElement;

    function remove(name: string): HTMLButtonElement {
      const found = root.querySelector<HTMLButtonElement>(`button[aria-label="Elimina ${name}"]`);
      if (found === null) {
        throw new Error(`no x for ${name}`);
      }
      return found;
    }

    it('sits in the corner of every card above the profile link, and asks once before deleting for good', async () => {
      const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
      const navigate = vi.spyOn(router, 'navigate');
      await open([NEREA, MARCO]);
      const x = remove('Nerea');
      expect(x.closest('li')).toBe(cards()[0]);
      expect(x.classList).toContain('ob-icon-btn');
      expect(x.querySelector('ob-icon')).not.toBeNull();
      expect(root.querySelector('button[aria-label="Elimina Marco Bellè"]')).not.toBeNull();

      x.click();
      await settle();
      expect(dialog().open).toBe(true);
      expect(dialog().getAttribute('aria-label')).toBe('Eliminare Nerea?');
      expect(dialog().textContent).toContain('Verranno cancellate per sempre anche tutte le sue chat, foto e ricordi.');
      expect(dialog().querySelector('input')).toBeNull();
      backend.expectNone(isPurge);
      expect(navigate).not.toHaveBeenCalled();

      button('Elimina', dialog()).click();
      const purge = backend.expectOne(isPurge);
      expect(purge.request.body).toBeNull();
      purge.flush(null, { status: 204, statusText: 'No Content' });
      await settle();
      expect(dialog().open).toBe(false);
      expect(names()).toEqual(['Marco Bellè']);
      expect(announce).toHaveBeenCalledWith('Hai eliminato Nerea.');
      backend.expectNone((request) => request.url.includes('purge-preview'));
    });

    it('keeps the card and shows the reason when the server refuses, and Annulla closes without a request', async () => {
      await open([NEREA]);
      remove('Nerea').click();
      await settle();
      button('Elimina', dialog()).click();
      backend
        .expectOne(isPurge)
        .flush(
          { code: 'CONFLICT', detail: "Un'operazione del personaggio è ancora in corso. Riprova tra poco." },
          { status: 409, statusText: 'Conflict' },
        );
      await settle();
      expect(dialog().open).toBe(true);
      expect(dialog().querySelector('[role="alert"]')?.textContent).toContain('ancora in corso');
      expect(names()).toEqual(['Nerea']);

      button('Annulla', dialog()).click();
      await settle();
      expect(dialog().open).toBe(false);
      expect(names()).toEqual(['Nerea']);
    });
  });

  it('shows the empty list with a link to the Creator, and the archived one without', async () => {
    await open([]);
    const empty = root.querySelector('ob-empty-state');
    expect(empty?.textContent).toContain('Nessun personaggio. Creane uno o importa un personaggio.');
    expect(empty?.querySelector('a[href="/characters/new"]')?.textContent).toContain('Nuovo personaggio');

    button('Archiviati').click();
    fixture.detectChanges();
    backend.expectOne(isList).flush({ items: [] });
    await settle();
    expect(root.querySelector('ob-empty-state')?.textContent).toContain('Nessun personaggio archiviato.');
    expect(root.querySelector('ob-empty-state a')).toBeNull();
    expect(root.querySelector('.demo')).toBeNull();
  });

  describe('the demo characters', () => {
    const DEMO = 'Aggiungi i personaggi dimostrativi';
    const isDemo = (request: { url: string; method: string }) =>
      request.method === 'POST' && request.url === `${LIST_URL}/demo`;

    it('are offered only while the list is empty, not to a search without matches', async () => {
      await open([NEREA]);
      expect(root.querySelector('.demo')).toBeNull();
      searchField().value = 'nessuno così';
      searchField().dispatchEvent(new Event('input'));
      await settle();
      expect(root.querySelector('ob-empty-state')).not.toBeNull();
      expect(root.querySelector('.demo')).toBeNull();
    });

    it('are added once and fill the list', async () => {
      const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
      await open([]);
      const add = button(DEMO);
      expect(document.getElementById(add.getAttribute('aria-describedby') ?? '')?.textContent).toContain('tre personaggi');
      add.click();
      add.click();
      fixture.detectChanges();
      expect(add.getAttribute('aria-disabled')).toBe('true');
      backend.expectOne(isDemo).flush({ created: [NEREA, MARCO], skipped: [] });
      await settle();
      backend.expectOne(isList).flush({ items: [NEREA, MARCO] });
      await settle();
      expect(names()).toEqual(['Nerea', 'Marco Bellè']);
      expect(root.querySelector('.demo')).toBeNull();
      expect(announce).toHaveBeenCalledWith('Personaggi dimostrativi aggiunti.');
    });

    it('say that they are archived when the server has none to add, and show a refusal', async () => {
      await open([]);
      button(DEMO).click();
      backend
        .expectOne(isDemo)
        .flush({ code: 'INTERNAL', detail: 'Errore interno.' }, { status: 500, statusText: 'Internal Server Error' });
      await settle();
      expect(root.querySelector('.error[role="alert"]')?.textContent).toContain('Errore interno.');

      button(DEMO).click();
      backend.expectOne(isDemo).flush({ created: [], skipped: ['Nerea Falchi'] });
      await settle();
      backend.expectOne(isList).flush({ items: [] });
      await settle();
      expect(root.querySelector('.error')).toBeNull();
      expect(root.querySelector('.demo')?.textContent).toContain('li trovi tra gli archiviati');
      expect(root.querySelector('.demo button')).toBeNull();
    });
  });

  it('shows a failed read with Riprova, which reads again', async () => {
    await open([], (request) => request.flush(null, { status: 503, statusText: 'Service Unavailable' }));
    const failure = root.querySelector('.failure[role="alert"]');
    expect(failure).not.toBeNull();
    button('Riprova').click();
    fixture.detectChanges();
    backend.expectOne(isList).flush({ items: [NEREA] });
    await settle();
    expect(names()).toEqual(['Nerea']);
  });

  it('imports a picked JSON file or picture and opens the new character, and shows a refusal until it is closed', async () => {
    const navigate = vi.spyOn(router, 'navigate').mockResolvedValue(true);
    await open([NEREA]);
    const input = root.querySelector<HTMLInputElement>('input[type="file"]');
    if (input === null) {
      throw new Error('no file input');
    }
    const click = vi.spyOn(input, 'click').mockImplementation(() => undefined);
    button('Importa un personaggio').click();
    expect(click).toHaveBeenCalledTimes(1);

    const pick = (name: string, type: string): void => {
      const file = new File(['{}'], name, { type });
      Object.defineProperty(input, 'files', { configurable: true, value: { length: 1, item: () => file } });
      input.dispatchEvent(new Event('change', { bubbles: true }));
    };
    const imported = (id: string) => ({
      character: { ...NEREA, id },
      assets_imported: 0,
      assets_without_data: 0,
      avatar_job: null,
    });

    pick('Mara.lyrveil-character.json', 'application/json');
    const json = await vi.waitFor(() => backend.expectOne('/api/v1/characters/import'));
    fixture.detectChanges();
    expect(root.querySelector('p.note[role="status"]')?.textContent).toContain('Importazione del personaggio in corso…');
    expect(((json.request.body as FormData).get('file') as File).name).toBe('Mara.lyrveil-character.json');
    json.flush(imported('c8'));
    await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith(['/characters', 'c8', 'edit']));

    pick('Mara.lyrveil.png', 'image/png');
    const picture = await vi.waitFor(() => backend.expectOne('/api/v1/characters/import'));
    expect(((picture.request.body as FormData).get('file') as File).name).toBe('Mara.lyrveil.png');
    picture.flush(imported('c9'));
    await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith(['/characters', 'c9', 'edit']));

    // The card of another application starts a new character (T-CHR-30).
    pick('Mia.png', 'image/png');
    (await vi.waitFor(() => backend.expectOne('/api/v1/characters/import'))).flush(
      { code: 'CHARACTER_CARD', detail: "Questa è una character card di un'altra app." },
      { status: 422, statusText: 'Unprocessable Entity' },
    );
    await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith(['/characters', 'new']));
    await settle();
    expect(root.querySelector('[role="alert"]')).toBeNull();

    pick('altra-app.png', 'image/png');
    (await vi.waitFor(() => backend.expectOne('/api/v1/characters/import'))).flush(
      { code: 'IMPORT_INVALID', detail: "L'immagine non contiene un personaggio di Lyrveil." },
      { status: 422, statusText: 'Unprocessable Entity' },
    );
    await settle();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain("L'immagine non contiene un personaggio di Lyrveil.");
    expect(navigate).toHaveBeenCalledTimes(3);
    button('Chiudi').click();
    fixture.detectChanges();
    expect(root.querySelector('[role="alert"]')).toBeNull();
  });
});
