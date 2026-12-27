import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { BookFields, LoreBook } from './lore.model';
import { LORE_SEARCH_DELAY_MS, WorldsStore } from './worlds-store';

function world(id: string, overrides: Partial<LoreBook> = {}): LoreBook {
  return {
    id,
    kind: 'world',
    character_id: null,
    name: `Mondo ${id}`,
    description: '',
    scan_depth: 4,
    token_budget: null,
    status: 'active',
    entry_count: 0,
    created_at: '2026-11-27T10:00:00.000Z',
    updated_at: '2026-11-27T10:00:00.000Z',
    ...overrides,
  };
}

const FIELDS: BookFields = { name: 'Aldara', description: '', scan_depth: 4, token_budget: null };

const isList = (request: { url: string }): boolean => request.url === '/api/v1/lore/worlds';

describe('WorldsStore', () => {
  let store: WorldsStore;
  let backend: HttpTestingController;

  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting()] });
    store = TestBed.inject(WorldsStore);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    vi.useRealTimers();
    backend.verify();
  });

  it('asks for the tab it shows and for the search once typing has rested', async () => {
    const loaded = store.showTab('archived');
    const first = backend.expectOne(isList);
    expect(first.request.params.get('status')).toBe('archived');
    expect(first.request.params.has('q')).toBe(false);
    first.flush({ items: [world('a', { status: 'archived' })] });
    await loaded;
    expect(store.items().map((item) => item.id)).toEqual(['a']);
    expect(store.loading()).toBe(false);

    store.search('mare');
    store.search('mare e');
    backend.expectNone(isList);
    await vi.advanceTimersByTimeAsync(LORE_SEARCH_DELAY_MS);
    const searched = backend.expectOne(isList);
    expect(searched.request.params.get('q')).toBe('mare e');
    searched.flush({ items: [] });
  });

  it('creates a world with POST and reloads, or keeps the reason of a refusal', async () => {
    const created = store.create(FIELDS);
    const post = backend.expectOne('/api/v1/lore/worlds');
    expect(post.request.method).toBe('POST');
    expect(post.request.body).toEqual(FIELDS);
    post.flush(world('a'));
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isList).flush({ items: [world('a')] });
    expect((await created)?.id).toBe('a');

    const refused = store.create({ ...FIELDS, name: '' });
    backend
      .expectOne('/api/v1/lore/worlds')
      .flush({ code: 'VALIDATION_ERROR', detail: 'Il nome non può essere vuoto.' }, { status: 422, statusText: 'Unprocessable Entity' });
    expect(await refused).toBeNull();
    expect(store.actionError()?.detail).toBe('Il nome non può essere vuoto.');
  });

  it('looks for a new world with the same name and entries when a create gets no answer (T-LOR-16)', async () => {
    const before = world('old', { name: 'Aldara' });
    const made = world('n', { name: 'Aldara' });
    const others = [before, world('b', { name: 'Aldara di mare' }), world('c', { name: 'Aldara', entry_count: 3 })];
    const shown = store.reload();
    backend.expectOne(isList).flush({ items: [before] });
    await shown;

    const lost = store.create(FIELDS);
    backend.expectOne('/api/v1/lore/worlds').error(new ProgressEvent('error'));
    await vi.advanceTimersByTimeAsync(0);
    const search = backend.expectOne(isList);
    expect([search.request.method, search.request.params.get('status')]).toEqual(['GET', 'active']);
    expect(search.request.params.get('q')).toBe('Aldara');
    search.flush({ items: others });
    expect(await lost).toBeNull();
    expect([store.actionError()?.code, store.maybeCreated()]).toEqual(['NETWORK', null]);

    // The next one looks first. The world is there now, so nothing is sent.
    const again = store.create({ ...FIELDS, name: 'Aldara la grigia' });
    backend.expectOne('/api/v1/lore/worlds?status=active&q=Aldara').flush({ items: [...others, made] });
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isList).flush({ items: [...others, made] });
    expect(await again).toBeNull();
    expect([store.actionError(), store.maybeCreated()]).toEqual([null, made]);
    expect(store.items()).toContainEqual(made);
    store.clearActionError();
    expect(store.maybeCreated()).toBeNull();
  });

  it('archives, restores and deletes through their routes', async () => {
    const archive = store.toggleArchive(world('a'));
    backend.expectOne('/api/v1/lore/books/a/archive').flush(world('a', { status: 'archived' }));
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isList).flush({ items: [] });
    expect(await archive).toBe(true);

    const restore = store.toggleArchive(world('a', { status: 'archived' }));
    backend.expectOne('/api/v1/lore/books/a/unarchive').flush(world('a'));
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isList).flush({ items: [] });
    expect(await restore).toBe(true);

    const removed = store.remove(world('a'));
    const request = backend.expectOne('/api/v1/lore/books/a');
    expect(request.request.method).toBe('DELETE');
    request.flush(null, { status: 204, statusText: 'No Content' });
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isList).flush({ items: [] });
    expect(await removed).toBe(true);
  });

  it('imports a file as multipart and reloads, or rejects with the reason and leaves the form\'s error alone', async () => {
    const file = new File(['{}'], 'aldara.lorebook.json', { type: 'application/json' });
    const imported = store.importWorld(file);
    const post = backend.expectOne('/api/v1/lore/worlds/import');
    expect(post.request.method).toBe('POST');
    expect(((post.request.body as FormData).get('file') as File).name).toBe('aldara.lorebook.json');
    post.flush({ book: world('n'), report: { entries: 0, disabled: 0, items: [] } });
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isList).flush({ items: [world('n')] });
    expect((await imported).book.id).toBe('n');
    expect(store.items().map((item) => item.id)).toEqual(['n']);

    const refused = store.importWorld(file);
    const outcome = expect(refused).rejects.toMatchObject({ code: 'IMPORT_INVALID', detail: 'Non è un lorebook.' });
    backend
      .expectOne('/api/v1/lore/worlds/import')
      .flush({ code: 'IMPORT_INVALID', detail: 'Non è un lorebook.' }, { status: 422, statusText: 'Unprocessable Entity' });
    await outcome;
    expect(store.actionError()).toBeNull();
  });
});
