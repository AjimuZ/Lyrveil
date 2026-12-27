import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { BookEditor } from './book-editor';
import { EntriesProposal, LoreBook, LoreEntry } from './lore.model';
import { StoryWriter } from './story-writer';

function book(overrides: Partial<LoreBook> = {}): LoreBook {
  return {
    id: 'w1',
    kind: 'world',
    character_id: null,
    name: 'Aldara',
    description: 'Un regno di mare.',
    scan_depth: 4,
    token_budget: null,
    status: 'active',
    entry_count: 1,
    created_at: '2026-11-27T10:00:00.000Z',
    updated_at: '2026-11-27T10:00:00.000Z',
    ...overrides,
  };
}

function entry(id: string, overrides: Partial<LoreEntry> = {}): LoreEntry {
  return {
    id,
    book_id: 'w1',
    title: `Voce ${id}`,
    content: 'Un faro bianco sulla scogliera.',
    keys: ['faro'],
    secondary_keys: [],
    exclude_keys: [],
    case_sensitive: false,
    constant: false,
    enabled: true,
    priority: 0,
    insertion_order: 100,
    note: '',
    never_inserted: false,
    created_at: '2026-11-27T10:00:00.000Z',
    updated_at: '2026-11-27T10:00:00.000Z',
    ...overrides,
  };
}

const PROPOSAL: EntriesProposal = {
  task: 'entries',
  entries: [
    { title: 'La locanda', content: 'La gestisce Oreste.', keys: ['locanda', 'oste'] },
    { title: 'Il mercato', content: 'Si tiene ogni sabato.', keys: ['mercato'] },
  ],
  left_out: { blocked: 0, repeated: 0, unusable: 0, keys: 0 },
};

const unprocessable = { status: 422, statusText: 'Unprocessable Entity' };

describe('BookEditor', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<BookEditor>;
  let root: HTMLElement;

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      fixture.detectChanges();
    }
  }

  /** Opens the editor on `shown` with `entries` and answers its two reads. */
  async function open(shown: LoreBook, entries: readonly LoreEntry[]): Promise<void> {
    fixture = TestBed.createComponent(BookEditor);
    fixture.componentRef.setInput('bookId', shown.id);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    backend.expectOne(`/api/v1/lore/books/${shown.id}`).flush(shown);
    backend.expectOne((request) => request.url === `/api/v1/lore/books/${shown.id}/entries`).flush({ items: entries });
    await settle();
    if (shown.kind === 'world') {
      // A world also lists what it is linked to, and the characters, scenarios and conversations it can be linked to.
      backend.expectOne(`/api/v1/lore/books/${shown.id}/links`).flush({ items: [] });
      for (const path of ['characters', 'scenarios', 'conversations']) {
        backend.expectOne((request) => request.url === `/api/v1/${path}`).flush({ items: [] });
      }
      await settle();
    }
  }

  /** Answers the reads that follow a change of the entries: the list and the book. */
  async function answerRefresh(shown: LoreBook, entries: readonly LoreEntry[]): Promise<void> {
    await vi.waitFor(() =>
      backend.expectOne((request) => request.url === `/api/v1/lore/books/${shown.id}/entries`).flush({ items: entries }),
    );
    await vi.waitFor(() => backend.expectOne(`/api/v1/lore/books/${shown.id}`).flush(shown));
    await settle();
  }

  function button(label: string): HTMLButtonElement {
    const found = [...root.querySelectorAll<HTMLButtonElement>('button')].find((item) =>
      (item.textContent ?? '').trim() === label,
    );
    if (found === undefined) {
      throw new Error(`no button says ${label}`);
    }
    return found;
  }

  function type(id: string, value: string): void {
    const control = root.querySelector<HTMLInputElement | HTMLTextAreaElement>(`#${id}`);
    if (control === null) {
      throw new Error(`no field ${id}`);
    }
    control.value = value;
    control.dispatchEvent(new Event('input', { bubbles: true }));
    fixture.detectChanges();
  }

  function submit(selector: string): void {
    root.querySelector(selector)?.dispatchEvent(new Event('submit', { cancelable: true }));
  }

  const text = (selector: string): string => root.querySelector(selector)?.textContent?.trim() ?? '';
  const proposed = (): number => root.querySelectorAll('[data-testid="proposed-entry"]').length;

  /** The writer gets the proposal of the text model. */
  function receive(): void {
    (fixture.debugElement.query(By.directive(StoryWriter)).componentInstance as StoryWriter).written.emit(PROPOSAL);
    fixture.detectChanges();
  }

  /** The `index`th element that matches `selector`; throws when there is none. */
  function nth(selector: string, index: number): HTMLElement {
    const found = root.querySelectorAll<HTMLElement>(selector)[index];
    if (found === undefined) {
      throw new Error(`no ${selector} at ${index}`);
    }
    return found;
  }

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting(), provideRouter([])] });
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  it('shows the settings and the entries, marking an entry too long to be inserted', async () => {
    await open(book(), [entry('a'), entry('b', { never_inserted: true, enabled: false, constant: true })]);

    expect(root.querySelector<HTMLInputElement>('#book-name')?.value).toBe('Aldara');
    expect(root.querySelector<HTMLInputElement>('#book-scan-depth')?.value).toBe('4');
    expect(root.querySelectorAll('.card')).toHaveLength(2);
    const second = nth('.card', 1);
    expect(second.textContent).toContain('Sempre attiva');
    expect(second.textContent).toContain('Disattivata');
    expect(second.querySelector('.warning')?.textContent).toContain('nessuna risposta la leggerà mai');
    expect(nth('.card', 0).querySelector('.warning')).toBeNull();
  });

  it('refuses a scan depth out of range before any request, and shows the server refusal next to its field', async () => {
    await open(book(), []);

    type('book-scan-depth', '21');
    submit('.form');
    fixture.detectChanges();
    expect(text('#book-scan-depth-error')).toBe('I messaggi da leggere devono essere un numero intero da 1 a 20.');
    backend.expectNone((request) => request.method === 'PUT');

    type('book-scan-depth', '6');
    type('book-budget', '300');
    type('book-name', 'Aldara II');
    submit('.form');
    const put = backend.expectOne('/api/v1/lore/books/w1');
    expect(put.request.method).toBe('PUT');
    expect(put.request.body).toEqual({
      name: 'Aldara II',
      description: 'Un regno di mare.',
      scan_depth: 6,
      token_budget: 300,
    });
    put.flush(
      { code: 'CONTENT_POLICY_BLOCKED', detail: 'Il campo «nome» descrive un minore o un contenuto che l\'app non consente.' },
      { status: 422, statusText: 'Unprocessable Entity' },
    );
    await settle();
    expect(text('#book-name-error')).toContain('«nome»');
    expect(root.querySelector('.form .error')).toBeNull();

    submit('.form');
    backend.expectOne('/api/v1/lore/books/w1').flush(book({ name: 'Aldara II', scan_depth: 6, token_budget: 300 }));
    await settle();
    expect(text('.saved')).toBe('Impostazioni salvate.');
    expect(root.querySelector('#book-name-error')).toBeNull();
  });

  it('creates an entry, reads the list again and announces an entry that is too long', async () => {
    await open(book({ entry_count: 0 }), []);
    expect(root.textContent).toContain('Questo libro non ha ancora voci.');

    button('Nuova voce').click();
    fixture.detectChanges();
    type('entry-content', 'Un testo lunghissimo.');
    submit('lyr-entry-form form');
    const post = backend.expectOne('/api/v1/lore/books/w1/entries');
    expect(post.request.method).toBe('POST');
    expect((post.request.body as { content: string }).content).toBe('Un testo lunghissimo.');
    post.flush(entry('n', { title: '', content: 'Un testo lunghissimo.', never_inserted: true }));
    await answerRefresh(book({ entry_count: 1 }), [entry('n', { title: '', content: 'Un testo lunghissimo.', never_inserted: true })]);

    expect(root.querySelector('lyr-entry-form')).toBeNull();
    expect(text('.warning[role="status"]')).toContain('«Un testo lunghissimo.»');
    expect(root.querySelectorAll('.card')).toHaveLength(1);
  });

  it('keeps the form open with the reason when the server refuses an entry', async () => {
    await open(book({ entry_count: 0 }), []);

    button('Nuova voce').click();
    fixture.detectChanges();
    type('entry-content', 'Un testo.');
    type('entry-keys', 'lui');
    submit('lyr-entry-form form');
    backend
      .expectOne('/api/v1/lore/books/w1/entries')
      .flush(
        { code: 'VALIDATION_ERROR', detail: 'La parola chiave «lui» non ha parole utili: contiene solo parole troppo comuni.' },
        unprocessable,
      );
    await settle();

    expect(text('#entry-keys-error')).toContain('«lui»');
    expect(root.querySelector('lyr-entry-form')).not.toBeNull();
  });

  it('saves the entries that the text model proposed, all together, and asks for more (T-LOR-16)', async () => {
    await open(book(), [entry('a')]);
    expect(text('lyr-more-entries summary')).toBe('Aggiungi voci da una descrizione');
    type('entries-story-text', 'La locanda e il mercato.');
    receive();
    expect(proposed()).toBe(2);
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(true);
    expect(document.activeElement?.id).toBe('proposals-title');

    type('proposal-0-content', 'La gestisce Oreste, un vecchio marinaio.');
    button('Salva 2 voci').click();
    fixture.detectChanges();
    expect(button('Salva 2 voci').disabled).toBe(true);
    // What is on its way cannot be dropped or changed.
    button('Scarta la proposta').click();
    fixture.detectChanges();
    expect(proposed()).toBe(2);
    expect(root.querySelector('#proposal-0-content')?.matches(':disabled')).toBe(true);
    const post = backend.expectOne('/api/v1/lore/books/w1/entries/batch');
    expect(post.request.body).toEqual({
      entries: [
        { title: 'La locanda', content: 'La gestisce Oreste, un vecchio marinaio.', keys: ['locanda', 'oste'] },
        PROPOSAL.entries[1],
      ],
    });
    const added = [entry('n', { title: 'La locanda' }), entry('m', { title: 'Il mercato', never_inserted: true })];
    post.flush({ items: added }, { status: 201, statusText: 'Created' });
    await answerRefresh(book({ entry_count: 3 }), [entry('a'), ...added]);

    expect(text('[data-testid="entries-saved"]')).toBe('2 voci aggiunte.');
    expect(text('.warning[role="status"]')).toContain('«Il mercato»');
    expect(root.querySelectorAll('.card')).toHaveLength(3);
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(false);
    expect(root.querySelector<HTMLTextAreaElement>('#entries-story-text')?.value).toBe('');

    receive();
    expect(proposed()).toBe(2);
    expect(root.querySelector('[data-testid="entries-saved"]')).toBeNull();
  });

  it('keeps the proposed entries with the reason when the server refuses them', async () => {
    await open(book(), []);
    receive();
    const refuse = async (detail: string, status = unprocessable): Promise<void> => {
      button('Salva 2 voci').click();
      const code = status === unprocessable ? 'VALIDATION_ERROR' : 'CONFLICT';
      backend.expectOne('/api/v1/lore/books/w1/entries/batch').flush({ code, detail }, status);
      await settle();
    };
    await refuse('Voce 2: La parola chiave «mercato» non ha parole utili: contiene solo parole troppo comuni.');
    expect(text('#proposal-1-keys-error')).toContain('«mercato»');
    expect(document.activeElement?.id).toBe('proposal-1-keys');
    expect(root.querySelector('lyr-more-entries [role="alert"]')).toBeNull();

    await refuse('Un libro può avere al massimo 500 voci.', { status: 409, statusText: 'Conflict' });
    expect(text('lyr-more-entries [role="alert"]')).toBe('Un libro può avere al massimo 500 voci.');
    expect(document.activeElement).toBe(nth('lyr-more-entries [role="alert"]', 0));
    expect(proposed()).toBe(2);

    button('Scarta la proposta').click();
    fixture.detectChanges();
    expect(proposed()).toBe(0);
    expect(document.activeElement?.id).toBe('entries-story-text');
  });

  it('says that the proposed entries may be saved when the answer is lost', async () => {
    await open(book(), [entry('a')]);
    receive();
    const save = (): void => {
      button('Salva 2 voci').click();
      fixture.detectChanges();
    };
    save();
    backend.expectOne('/api/v1/lore/books/w1/entries/batch').error(new ProgressEvent('error'));
    await vi.waitFor(() => backend.expectOne('/api/v1/lore/books/w1').flush(book()));
    const alert = 'lyr-more-entries [role="alert"]';
    await vi.waitFor(() => {
      fixture.detectChanges();
      expect(text(alert)).toContain('Lyrveil non risponde');
      expect(button('Salva 2 voci').disabled).toBe(false);
    });

    // Before it sends them again it reads the book, which has them by now.
    save();
    const grown = book({ entry_count: 3 });
    backend.expectOne('/api/v1/lore/books/w1').flush(grown);
    await answerRefresh(grown, [entry('a'), entry('n'), entry('m')]);
    await vi.waitFor(() => {
      fixture.detectChanges();
      expect(text(alert)).toContain('forse queste sono già salvate');
      expect(document.activeElement).toBe(nth(alert, 0));
      expect(button('Scarta la proposta').disabled).toBe(false);
    });
    expect(root.querySelectorAll('.card')).toHaveLength(3);
    expect(proposed()).toBe(2);

    button('Scarta la proposta').click();
    fixture.detectChanges();
    receive();
    expect(root.querySelector(alert)).toBeNull();
  });

  it('switches an entry off, and deletes one after a confirmation', async () => {
    await open(book({ entry_count: 2 }), [entry('a'), entry('b')]);

    nth('button[aria-pressed]', 0).click();
    const put = backend.expectOne('/api/v1/lore/entries/a');
    expect(put.request.method).toBe('PUT');
    expect((put.request.body as { enabled: boolean; keys: string[] }).enabled).toBe(false);
    put.flush(entry('a', { enabled: false }));
    await answerRefresh(book({ entry_count: 2 }), [entry('a', { enabled: false }), entry('b')]);
    expect(nth('.card', 0).textContent).toContain('Disattivata');

    nth('.card .ob-btn--danger', 1).click();
    fixture.detectChanges();
    expect(root.textContent).toContain('Eliminare la voce «Voce b»?');
    expect(backend.match(() => true)).toHaveLength(0);
    button('Elimina voce').click();
    const removal = backend.expectOne('/api/v1/lore/entries/b');
    expect(removal.request.method).toBe('DELETE');
    removal.flush(null, { status: 204, statusText: 'No Content' });
    await answerRefresh(book({ entry_count: 1 }), [entry('a', { enabled: false })]);
    expect(root.querySelectorAll('.card')).toHaveLength(1);
  });

  it('archives a world and deletes it after a confirmation, then reports it removed', async () => {
    await open(book(), []);
    let removed = 0;
    fixture.componentInstance.removed.subscribe(() => {
      removed++;
      // The screen leaves now, and must not be asked about entries for a world that is gone.
      expect(fixture.componentInstance.hasUnsavedChanges()).toBe(false);
    });

    expect(root.querySelector('a[href="/chats?world=w1"]')?.textContent?.trim()).toBe('Inizia conversazione');
    button('Archivia').click();
    backend.expectOne('/api/v1/lore/books/w1/archive').flush(book({ status: 'archived' }));
    await settle();
    expect(text('.banner')).toContain('archiviato');
    expect(root.querySelector('a[href^="/chats"]')).toBeNull();
    expect(root.textContent).toContain('Ripristina');

    receive();
    button('Elimina').click();
    fixture.detectChanges();
    expect(root.textContent).toContain('Eliminare il mondo «Aldara» con le sue voci?');
    button('Elimina mondo').click();
    const request = backend.expectOne('/api/v1/lore/books/w1');
    expect(request.request.method).toBe('DELETE');
    request.flush(null, { status: 204, statusText: 'No Content' });
    await settle();
    expect(removed).toBe(1);
  });

  it('copies a world once and reports the copy, or shows why it was refused (T-LOR-13)', async () => {
    await open(book(), []);
    const copies: string[] = [];
    fixture.componentInstance.duplicated.subscribe((id) => copies.push(id));

    const hint = button('Duplica').getAttribute('aria-describedby') ?? '';
    expect(text(`#${hint}`)).toBe('La copia ha le stesse voci e nessun collegamento.');
    button('Duplica').click();
    fixture.detectChanges();
    expect(button('Duplica').disabled).toBe(true);
    backend
      .expectOne('/api/v1/lore/books/w1/duplicate')
      .flush({ code: 'CONTENT_POLICY_BLOCKED', detail: 'Il campo «contenuto» descrive un minore.' }, unprocessable);
    await vi.waitFor(async () => {
      await settle();
      expect(text('.error[role="alert"]')).toBe('Il campo «contenuto» descrive un minore.');
      expect(button('Duplica').disabled).toBe(false);
    });
    expect(copies).toEqual([]);

    button('Duplica').click();
    const request = backend.expectOne('/api/v1/lore/books/w1/duplicate');
    expect(request.request.method).toBe('POST');
    request.flush(book({ id: 'w2', name: 'Aldara (copia)' }));
    await vi.waitFor(() => expect(copies).toEqual(['w2']));
    await settle();
    expect(root.querySelector('.error')).toBeNull();
  });

  it('edits only the scan depth and the budget of a character\'s own book', async () => {
    await open(book({ id: 'o1', kind: 'character', character_id: 'c1', name: 'Alba', entry_count: 0 }), []);

    expect(root.querySelector('#book-name')).toBeNull();
    expect(root.querySelector('#book-scan-depth')).not.toBeNull();
    expect(root.textContent).not.toContain('Archivia');
    expect(root.textContent).not.toContain('Elimina mondo');
    expect(root.textContent).not.toContain('Duplica');
    expect(root.textContent).not.toContain('La copia ha');
    expect(root.querySelector('lyr-more-entries')).toBeNull();
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(false);
  });

  it('exports an own book too, under the name the server gives, and shows why an export failed', async () => {
    const names: string[] = [];
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: vi.fn(() => 'blob:test') });
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      names.push(this.download);
    });
    await open(book({ id: 'o1', kind: 'character', character_id: 'c1', name: 'Alba', entry_count: 0 }), []);

    button('Esporta').click();
    backend.expectOne('/api/v1/lore/books/o1/export').flush(new Blob(['{}'], { type: 'application/json' }), {
      headers: { 'Content-Disposition': 'attachment; filename="Alba.lorebook.json"' },
    });
    await vi.waitFor(() => expect(names).toEqual(['Alba.lorebook.json']));
    await settle();

    button('Esporta').click();
    const problem = JSON.stringify({ code: 'NOT_FOUND', detail: 'Il libro non esiste.' });
    backend
      .expectOne('/api/v1/lore/books/o1/export')
      .flush(new Blob([problem], { type: 'application/problem+json' }), { status: 404, statusText: 'Not Found' });
    await vi.waitFor(async () => {
      await settle();
      expect(text('.error[role="alert"]')).toBe('Il libro non esiste.');
    });
    expect(names).toHaveLength(1);
    click.mockRestore();
  });
});
