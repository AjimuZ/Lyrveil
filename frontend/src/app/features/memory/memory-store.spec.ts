import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { MemoryDetail, MemoryDoubt, MemoryItem, NewMemory, ProposalChange, ProposalList } from './memory.model';
import { MEMORY_SEARCH_DELAY_MS, MemoryStudioStore } from './memory-store';

function memory(id: string, overrides: Partial<MemoryItem> = {}): MemoryItem {
  return {
    id,
    character_id: 'c1',
    scope: 'conversation',
    conversation_id: 'chat1',
    kind: 'user_fact',
    content: `Ricordo ${id}`,
    subject_key: null,
    value_text: null,
    provenance: 'stated',
    durability: 'lasting',
    status: 'active',
    importance: 3,
    confidence: 0.95,
    locked: false,
    needs_review: false,
    expires_at: null,
    conflict_group_id: null,
    version: 1,
    updated_at: '2026-11-07T10:00:00.000Z',
    source_count: 1,
    ...overrides,
  };
}

/** A contradiction of chat1 between the memories with these ids, all uncertain. */
function doubt(...ids: string[]): MemoryDoubt {
  const memories = ids.map((id) => ({
    ...memory(id, { status: 'uncertain', conflict_group_id: 'g1' }),
    sources: [],
    conflict: [],
  }));
  return { conversation_id: 'chat1', memories };
}

/** What GET /memories/proposals answers: a proposal for the age for each id. */
function proposals(...ids: string[]): ProposalList {
  return {
    items: ids.map((id) => ({
      memory: { ...memory(id, { kind: 'identity_candidate' }), sources: [], conflict: [] },
      field: 'identity.age',
      value: '40',
      photo_tag: null,
    })),
    fields: [{ path: 'identity.age', mode: 'replace', current: '34', locked: false }],
  };
}

const isMemories = (request: { url: string }): boolean => request.url === '/api/v1/memories';
const isConflicts = (request: { url: string }): boolean => request.url === '/api/v1/memories/conflicts';
const isProposals = (request: { url: string }): boolean => request.url === '/api/v1/memories/proposals';
const isChats = (request: { url: string }): boolean => request.url === '/api/v1/conversations';
const isSettings = (request: { url: string }): boolean => request.url === '/api/v1/settings';

describe('MemoryStudioStore', () => {
  let store: MemoryStudioStore;
  let backend: HttpTestingController;

  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting()] });
    store = TestBed.inject(MemoryStudioStore);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    vi.useRealTimers();
    backend.verify();
  });

  /** Opens the screen for character c1 and answers the chat list, the settings and the first page of memories. */
  async function open(
    items: readonly MemoryItem[],
    conversation: string | null = null,
    diagnosticMode = false,
  ): Promise<TestRequest> {
    const opened = store.open('c1', conversation);
    backend.expectOne(isChats).flush({ items: [] });
    backend.expectOne(isSettings).flush({ 'app.diagnostic_mode': diagnosticMode });
    const first = backend.expectOne(isMemories);
    first.flush({ items, next_cursor: null });
    await opened;
    return first;
  }

  it('asks for the memories in use of the character and of the chosen chat', async () => {
    const request = await open([memory('a')], 'chat1');

    expect(request.request.params.get('character_id')).toBe('c1');
    expect(request.request.params.get('conversation_id')).toBe('chat1');
    expect(request.request.params.getAll('status')).toEqual(['active', 'uncertain']);
    expect(request.request.params.has('q')).toBe(false);
    expect(store.memories().data.map((item) => item.id)).toEqual(['a']);
    expect(store.memories().loading).toBe(false);
  });

  it('sends each filter and a search once typing rests', async () => {
    await open([]);

    const filtered = store.setFilters({ status: 'superseded', kind: 'promise', provenance: 'inferred', lock: 'locked' });
    const request = backend.expectOne(isMemories);
    expect(request.request.params.getAll('status')).toEqual(['superseded']);
    expect(request.request.params.get('kind')).toBe('promise');
    expect(request.request.params.get('provenance')).toBe('inferred');
    expect(request.request.params.get('locked')).toBe('true');
    request.flush({ items: [], next_cursor: null });
    await filtered;

    store.search('gat');
    store.search('gatto');
    await vi.advanceTimersByTimeAsync(MEMORY_SEARCH_DELAY_MS - 1);
    backend.expectNone(isMemories);
    await vi.advanceTimersByTimeAsync(1);
    const searched = backend.expectOne(isMemories);
    expect(searched.request.params.get('q')).toBe('gatto');
    searched.flush({ items: [], next_cursor: null });
    backend.expectOne((request) => request.url === '/api/v1/episodes').flush({ items: [] });
  });

  it('lists one memory alone when a chat opened it, until the user asks for all (T-MSG-21)', async () => {
    const opened = store.open('c1', 'chat1', 'old');
    backend.expectOne(isChats).flush({ items: [] });
    backend.expectOne(isSettings).flush({ 'app.diagnostic_mode': false });
    const source = { message_id: 'm1', conversation_id: 'chat1', seq: 1, author: 'user', excerpt: 'Ciao', valid: true };
    const detail: MemoryDetail = { ...memory('old', { status: 'superseded', source_count: 0 }), sources: [source], conflict: [] };
    backend.expectOne('/api/v1/memories/old').flush(detail);
    await opened;
    expect(store.only()).toBe('old');
    expect(store.memories().data.map((item) => [item.id, item.source_count])).toEqual([['old', 1]]);
    expect(store.hasMore()).toBe(false);

    const all = store.showAll();
    backend.expectOne(isMemories).flush({ items: [memory('a'), memory('b')], next_cursor: null });
    await all;
    expect(store.only()).toBeNull();
    expect(store.memories().data).toHaveLength(2);
  });

  it('shows every memory again after the one opened from a chat is deleted (T-MSG-21)', async () => {
    const opened = store.open('c1', null, 'old');
    backend.expectOne(isChats).flush({ items: [] });
    backend.expectOne(isSettings).flush({ 'app.diagnostic_mode': false });
    backend.expectOne('/api/v1/memories/old').flush({ ...memory('old'), sources: [], conflict: [] });
    await opened;

    const removed = store.remove(memory('old'));
    backend.expectOne((request) => request.method === 'DELETE').flush(null, { status: 204, statusText: 'No Content' });
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isMemories).flush({ items: [memory('a')], next_cursor: null });
    expect(await removed).toBe(true);
    expect(store.only()).toBeNull();
    expect(store.memories().data.map((item) => item.id)).toEqual(['a']);
  });

  it('appends the next page with its cursor', async () => {
    const opened = store.open('c1', null);
    backend.expectOne(isChats).flush({ items: [] });
    backend.expectOne(isSettings).flush({ 'app.diagnostic_mode': false });
    backend.expectOne(isMemories).flush({ items: [memory('a')], next_cursor: 'cursor-1' });
    await opened;
    expect(store.hasMore()).toBe(true);

    const more = store.loadMore();
    const request = backend.expectOne(isMemories);
    expect(request.request.params.get('cursor')).toBe('cursor-1');
    request.flush({ items: [memory('b')], next_cursor: null });
    await more;

    expect(store.memories().data.map((item) => item.id)).toEqual(['a', 'b']);
    expect(store.hasMore()).toBe(false);
  });

  it('edits with PATCH, locks, confirms and reloads the list after each', async () => {
    await open([memory('a')]);
    const item = memory('a');

    const edited = store.edit(item, { content: 'Nuovo testo', importance: 5 });
    const patch = backend.expectOne('/api/v1/memories/a');
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ content: 'Nuovo testo', importance: 5 });
    patch.flush({ ...item, sources: [], conflict: [] });
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isMemories).flush({ items: [memory('a', { content: 'Nuovo testo' })], next_cursor: null });
    expect(await edited).toBe(true);
    expect(store.memories().data[0]?.content).toBe('Nuovo testo');

    for (const [work, path] of [
      [() => store.setLocked(item, true), '/api/v1/memories/a/lock'],
      [() => store.setLocked(item, false), '/api/v1/memories/a/unlock'],
      [() => store.confirm(item), '/api/v1/memories/a/confirm'],
    ] as const) {
      const done = work();
      const post = backend.expectOne(path);
      expect(post.request.method).toBe('POST');
      post.flush({ ...item, sources: [], conflict: [] });
      await vi.advanceTimersByTimeAsync(0);
      backend.expectOne(isMemories).flush({ items: [item], next_cursor: null });
      expect(await done).toBe(true);
    }
  });

  it('adds a memory by hand to the chosen chat and reads the list again (P21.13)', async () => {
    await open([], 'chat1');
    const nuts: NewMemory = { content: 'Marco è allergico alle noci.', kind: 'user_fact', importance: 5 };

    const added = store.create(nuts);
    const post = backend.expectOne(isMemories);
    expect(post.request.method).toBe('POST');
    expect(post.request.body).toEqual({ conversation_id: 'chat1', character_id: 'c1', ...nuts });
    post.flush({ ...memory('n', nuts), sources: [], conflict: [] }, { status: 201, statusText: 'Created' });
    await vi.advanceTimersByTimeAsync(0);
    const read = backend.expectOne(isMemories);
    expect([read.request.method, read.request.params.get('conversation_id')]).toEqual(['GET', 'chat1']);
    read.flush({ items: [memory('n', nuts)], next_cursor: null });
    expect(await added).toBe(true);
    expect(store.memories().data.map((item) => item.id)).toEqual(['n']);

    const again = store.create(nuts);
    backend
      .expectOne(isMemories)
      .flush(
        { code: 'CONFLICT', detail: 'Esiste già un ricordo con lo stesso contenuto.' },
        { status: 409, statusText: 'Conflict' },
      );
    expect(await again).toBe(false);
    expect(store.actionError()?.detail).toBe('Esiste già un ricordo con lo stesso contenuto.');
    backend.expectNone(isMemories);
  });

  it('lists every memory again after one is added beside the memory a chat opened (P21.13, T-MSG-21)', async () => {
    const opened = store.open('c1', 'chat1', 'old');
    backend.expectOne(isChats).flush({ items: [] });
    backend.expectOne(isSettings).flush({ 'app.diagnostic_mode': false });
    backend.expectOne('/api/v1/memories/old').flush({ ...memory('old'), sources: [], conflict: [] });
    await opened;

    const nuts: NewMemory = { content: 'Marco è allergico alle noci.', kind: 'user_fact', importance: 5 };
    const added = store.create(nuts);
    backend
      .expectOne(isMemories)
      .flush({ ...memory('n', nuts), sources: [], conflict: [] }, { status: 201, statusText: 'Created' });
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isMemories).flush({ items: [memory('n', nuts), memory('old')], next_cursor: null });
    expect(await added).toBe(true);
    expect(store.only()).toBeNull();
    expect(store.memories().data.map((item) => item.id)).toEqual(['n', 'old']);
  });

  it('adds no memory without a chosen chat (P21.13)', async () => {
    await open([]);
    expect(await store.create({ content: 'Ama il mare.', kind: 'user_preference', importance: 3 })).toBe(false);
    backend.expectNone(isMemories);
  });

  it('keeps the reason of a refused edit and changes nothing', async () => {
    await open([memory('a')]);

    const refused = store.edit(memory('a'), { content: 'Doppione' });
    backend
      .expectOne('/api/v1/memories/a')
      .flush(
        { code: 'CONFLICT', detail: 'Esiste già un ricordo con lo stesso contenuto.' },
        { status: 409, statusText: 'Conflict' },
      );

    expect(await refused).toBe(false);
    expect(store.actionError()?.detail).toBe('Esiste già un ricordo con lo stesso contenuto.');
    backend.expectNone(isMemories);
  });

  it('opens the sources and the history of a memory and refreshes them after a change', async () => {
    await open([memory('a')]);
    const detail: MemoryDetail = {
      ...memory('a'),
      sources: [{ message_id: 'm1', conversation_id: 'chat1', seq: 1, author: 'user', excerpt: 'Ciao', valid: true }],
      conflict: [],
    };

    const shown = store.openDetails('a');
    backend.expectOne('/api/v1/memories/a').flush(detail);
    backend.expectOne('/api/v1/memories/a/revisions').flush({ items: [] });
    await shown;
    expect(store.opened()['a']?.detail.sources[0]?.seq).toBe(1);

    const locked = store.setLocked(memory('a'), true);
    backend.expectOne('/api/v1/memories/a/lock').flush(detail);
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isMemories).flush({ items: [memory('a', { locked: true })], next_cursor: null });
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne('/api/v1/memories/a').flush({ ...detail, locked: true });
    backend.expectOne('/api/v1/memories/a/revisions').flush({ items: [] });
    await locked;
    expect(store.opened()['a']?.detail.locked).toBe(true);

    store.closeDetails('a');
    expect(store.opened()).toEqual({});
  });

  it('deletes with DELETE and reads the list again', async () => {
    await open([memory('a')]);

    const removed = store.remove(memory('a'));
    const request = backend.expectOne('/api/v1/memories/a');
    expect(request.request.method).toBe('DELETE');
    request.flush(null, { status: 204, statusText: 'No Content' });
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });

    expect(await removed).toBe(true);
    expect(store.memories().data).toEqual([]);
  });

  it('reads the contradictions of the chosen chat, settles one and reads both lists again (T-MEM-26)', async () => {
    await open([], 'chat1');

    const listed = store.loadConflicts();
    const request = backend.expectOne(isConflicts);
    expect(request.request.params.get('character_id')).toBe('c1');
    expect(request.request.params.get('conversation_id')).toBe('chat1');
    const found = doubt('rossi', 'bianchi', 'verdi');
    request.flush({ items: [found] });
    await listed;
    expect(store.conflicts().data).toEqual([found]);
    expect(store.conflicts().loading).toBe(false);

    const shown = store.openDetails('rossi');
    backend.expectOne('/api/v1/memories/rossi').flush(found.memories[0] as MemoryDetail);
    backend.expectOne('/api/v1/memories/rossi/revisions').flush({ items: [] });
    await shown;

    const settled = store.resolve(found, ['bianchi', 'verdi']);
    const choice = backend.expectOne('/api/v1/memories/rossi/resolve');
    expect(choice.request.method).toBe('POST');
    expect(choice.request.body).toEqual({ keep: ['bianchi', 'verdi'], refute: ['rossi'] });
    choice.flush(null, { status: 204, statusText: 'No Content' });
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isConflicts).flush({ items: [] });
    backend.expectOne(isMemories).flush({ items: [memory('bianchi'), memory('verdi')], next_cursor: null });

    expect(await settled).toBe(true);
    expect(store.conflicts().data).toEqual([]);
    expect(store.memories().data.map((item) => item.id)).toEqual(['bianchi', 'verdi']);
    expect(store.opened()).toEqual({});
  });

  it('reads the contradictions again when the server says they changed, and only then (T-MEM-26)', async () => {
    await open([]);
    const seen = doubt('rossi', 'bianchi');

    const refused = store.resolve(seen, ['rossi']);
    backend
      .expectOne('/api/v1/memories/rossi/resolve')
      .flush({ code: 'CONFLICT', detail: 'Sono cambiati.' }, { status: 409, statusText: 'Conflict' });
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isConflicts).flush({ items: [doubt('rossi', 'bianchi', 'verdi')] });
    expect(await refused).toBe(false);
    expect(store.actionError()?.detail).toBe('Sono cambiati.');
    expect(store.conflicts().data[0]?.memories.map((item) => item.id)).toEqual(['rossi', 'bianchi', 'verdi']);

    const failed = store.resolve(seen, ['rossi']);
    backend
      .expectOne('/api/v1/memories/rossi/resolve')
      .flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    expect(await failed).toBe(false);
    expect(store.actionError()?.code).toBe('INTERNAL');
    backend.expectNone(isConflicts);
    backend.expectNone(isMemories);

    const selected = store.selectConversation('chat1');
    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });
    await selected;
    expect(store.conflicts()).toEqual({ data: [], loading: true, error: null });
    expect(store.actionError()).toBeNull();
  });

  it('reads the proposals of the chosen chat, applies one and reads both lists again (T-CON-12)', async () => {
    await open([], 'chat1');
    const read = store.loadProposals();
    const request = backend.expectOne(isProposals);
    expect(request.request.params.get('character_id')).toBe('c1');
    expect(request.request.params.get('conversation_id')).toBe('chat1');
    request.flush(proposals('p1', 'p2'));
    await read;
    expect(store.proposals()).toEqual({ data: proposals('p1', 'p2'), loading: false, error: null });

    const change: ProposalChange = { field: 'identity.age', value: '40', photo_tag: null, current: '34' };
    const applied = store.applyProposal(memory('p1'), change);
    const post = backend.expectOne('/api/v1/memories/p1/apply-to-profile');
    expect(post.request.method).toBe('POST');
    expect(post.request.body).toEqual(change);
    post.flush({ character_id: 'c1', version_no: 3, changed: true });
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isProposals).flush(proposals('p2'));
    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });
    expect(await applied).toEqual({ character_id: 'c1', version_no: 3, changed: true });
    expect(store.proposals().data.items.map((item) => item.memory.id)).toEqual(['p2']);
  });

  it('reads the proposals again when the card changed meanwhile, and only then (T-CON-12)', async () => {
    await open([]);
    const change: ProposalChange = { field: 'identity.age', value: '17', photo_tag: null, current: '34' };
    const young = store.applyProposal(memory('p1'), change);
    backend
      .expectOne('/api/v1/memories/p1/apply-to-profile')
      .flush({ code: 'VALIDATION_ERROR', detail: "L'età deve essere almeno 18." }, { status: 422, statusText: 'Unprocessable' });
    expect(await young).toBeNull();
    expect(store.actionError()?.detail).toBe("L'età deve essere almeno 18.");
    backend.expectNone(isProposals);

    const stale = store.applyProposal(memory('p1'), change);
    backend
      .expectOne('/api/v1/memories/p1/apply-to-profile')
      .flush({ code: 'CONFLICT', detail: 'La scheda è cambiata.' }, { status: 409, statusText: 'Conflict' });
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isProposals).flush(proposals('p1'));
    expect(await stale).toBeNull();
    expect(store.actionError()?.detail).toBe('La scheda è cambiata.');
  });

  it('ignores a proposal by deleting its memory, and reads both lists again (T-CON-12)', async () => {
    await open([memory('p1')]);
    const ignored = store.ignoreProposal(memory('p1'));
    const request = backend.expectOne('/api/v1/memories/p1');
    expect(request.request.method).toBe('DELETE');
    request.flush(null, { status: 204, statusText: 'No Content' });
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isProposals).flush(proposals());
    expect(await ignored).toBe(true);
    expect(store.proposals().data.items).toEqual([]);
  });

  it('drops the contradictions and proposals of a chat that answer after another one was chosen', async () => {
    await open([], 'chat1');
    const reads = [store.loadConflicts(), store.loadProposals()];
    const conflicts = backend.expectOne(isConflicts);
    const late = backend.expectOne(isProposals);

    const chosen = store.selectConversation('chat2');
    conflicts.flush({ items: [doubt('a', 'b')] });
    late.flush(proposals('p'));
    await Promise.all(reads);
    expect(store.conflicts()).toEqual({ data: [], loading: true, error: null });
    expect(store.proposals().data.items).toEqual([]);

    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });
    await chosen;
  });

  it('reads the relationship and its history of the character in the chosen chat, and nothing without one', async () => {
    await open([], 'chat1');

    const loaded = store.loadRelationship();
    backend.expectOne('/api/v1/conversations/chat1/relationship?character_id=c1').flush({ written: false });
    backend.expectOne('/api/v1/conversations/chat1/relationship/history?character_id=c1').flush({ items: [] });
    await loaded;
    expect(store.relationship().data?.written).toBe(false);

    const selected = store.selectConversation(null);
    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });
    await selected;
    await store.loadRelationship();
    await store.loadSummaries();
    backend.expectNone((request) => request.url.includes('/relationship') || request.url.includes('/summaries'));
  });

  it('follows the diagnostic setting, off by default, and asks for no replies without a chosen chat', async () => {
    await open([]);
    await vi.advanceTimersByTimeAsync(0);
    expect(store.diagnosticMode()).toBe(false);

    await open([], null, true);
    await vi.advanceTimersByTimeAsync(0);
    expect(store.diagnosticMode()).toBe(true);
    await store.loadReplies();
    backend.expectNone((request) => request.url.includes('/diagnostics'));
  });

  it('lists the replies with a stored assembly and shows the one that was chosen', async () => {
    await open([], 'chat1', true);
    await vi.advanceTimersByTimeAsync(0);
    expect(store.diagnosticMode()).toBe(true);

    const listed = store.loadReplies();
    const reply = {
      message_id: 'm2',
      seq: 2,
      excerpt: 'Ciao!',
      token_total: 410,
      context_limit: 8192,
      created_at: '2026-11-07T10:00:00.000Z',
    };
    backend.expectOne('/api/v1/conversations/chat1/diagnostics').flush({ items: [reply] });
    await listed;
    expect(store.replies().data.map((item) => item.message_id)).toEqual(['m2']);

    const chosen = store.selectReply('m2');
    backend.expectOne('/api/v1/messages/m2/diagnostics').flush({ message_id: 'm2', token_total: 410, memories: [] });
    await chosen;
    expect(store.reply()).toBe('m2');
    expect(store.diagnostics().data?.token_total).toBe(410);

    await store.selectReply(null);
    expect(store.diagnostics().data).toBeNull();
    backend.expectNone((request) => request.url.includes('/diagnostics'));
  });

  it('keeps the refusal when the mode was turned off and forgets the assembly when the chat changes', async () => {
    await open([], 'chat1', true);
    await vi.advanceTimersByTimeAsync(0);

    const refused = store.loadReplies();
    backend
      .expectOne('/api/v1/conversations/chat1/diagnostics')
      .flush({ code: 'NOT_FOUND' }, { status: 404, statusText: 'Not Found' });
    await refused;
    expect(store.replies().error?.code).toBe('NOT_FOUND');

    const chosen = store.selectReply('m2');
    backend.expectOne('/api/v1/messages/m2/diagnostics').flush({ message_id: 'm2' });
    await chosen;
    const selected = store.selectConversation('chat2');
    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });
    await selected;
    expect(store.reply()).toBeNull();
    expect(store.diagnostics().data).toBeNull();
    expect(store.replies().data).toEqual([]);
  });

  it('keeps the rows and sets the error when a read fails', async () => {
    await open([memory('a')]);

    const reload = store.reloadMemories();
    backend.expectOne(isMemories).flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    await reload;

    expect(store.memories().data.map((item) => item.id)).toEqual(['a']);
    expect(store.memories().error?.code).toBe('INTERNAL');
  });
});
