import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { Announcer } from '../../core/shell/announcer';
import { MemoryDetail, MemoryItem, Proposal } from './memory.model';
import { MemoryStudioScreen } from './memory-studio-screen';

@Component({ selector: 'lyr-stub', template: '' })
class Stub {}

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

/** An uncertain memory of the contradiction g1, with one source message. */
function doubted(id: string, content: string, seq: number, overrides: Partial<MemoryItem> = {}): MemoryDetail {
  return {
    ...memory(id, { content, status: 'uncertain', conflict_group_id: 'g1', ...overrides }),
    sources: [{ message_id: `m${seq}`, conversation_id: 'chat1', seq, author: 'user', excerpt: `Messaggio di ${id}`, valid: true }],
    conflict: [],
  };
}

/** A proposal to set the age of the character to 40, with one source message. */
function older(id: string): Proposal {
  const candidate = { kind: 'identity_candidate', status: 'active', conflict_group_id: null } as const;
  return { memory: doubted(id, 'Dario ha 40 anni.', 5, candidate), field: 'identity.age', value: '40', photo_tag: null };
}

const CHAT = { id: 'chat1', title: 'Dario', character_id: 'c1' };
/** Also the groups that the character has left. */
const CHATS = '/api/v1/conversations?character_id=c1&include_past=true';
const isMemories = (request: { url: string }): boolean => request.url === '/api/v1/memories';
const isConflicts = (request: { url: string }): boolean => request.url === '/api/v1/memories/conflicts';
const isProposals = (request: { url: string }): boolean => request.url === '/api/v1/memories/proposals';

describe('MemoryStudioScreen', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<MemoryStudioScreen>;
  let root: HTMLElement;

  /** Lets the pending promises finish and renders. */
  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  function buttonIn(scope: Element, name: string): HTMLButtonElement {
    const found = [...scope.querySelectorAll<HTMLButtonElement>('button')].find((candidate) => candidate.textContent?.trim() === name);
    if (found === undefined) {
      throw new Error(`no button named ${name}`);
    }
    return found;
  }

  async function click(scope: Element, name: string): Promise<void> {
    buttonIn(scope, name).click();
    await settle();
  }

  /** Shows the Conflitti tab with these contradictions, each a list of memories. */
  async function openConflicts(...doubts: readonly (readonly MemoryDetail[])[]): Promise<void> {
    await click(root, 'Conflitti');
    await answerConflicts(...doubts);
  }

  async function answerConflicts(...doubts: readonly (readonly MemoryDetail[])[]): Promise<void> {
    backend
      .expectOne(isConflicts)
      .flush({ items: doubts.map((memories) => ({ conversation_id: 'chat1', memories })) });
    await settle();
  }

  /** Accepts the choice and answers the two lists that are read again; returns the body that was sent. */
  async function acceptChoice(id: string, left: readonly MemoryItem[]): Promise<unknown> {
    const choice = backend.expectOne(`/api/v1/memories/${id}/resolve`);
    expect(choice.request.method).toBe('POST');
    choice.flush(null, { status: 204, statusText: 'No Content' });
    await settle();
    backend.expectOne(isMemories).flush({ items: left, next_cursor: null });
    await answerConflicts();
    return choice.request.body;
  }

  /** Chooses a conversation at the top, or all of them for '', and answers the list of memories. */
  async function chooseChat(id: string, items: readonly MemoryItem[] = []): Promise<void> {
    change('#memory-conversation', id, 'change');
    await settle();
    backend.expectOne(isMemories).flush({ items, next_cursor: null });
    await settle();
  }

  /** Gives a field its value and the event that a user's input or choice sends. */
  function change(selector: string, value: string, event: 'input' | 'change'): void {
    const field = root.querySelector(selector) as HTMLSelectElement | HTMLTextAreaElement;
    field.value = value;
    field.dispatchEvent(new Event(event, { bubbles: true }));
  }

  const newMemory = (): HTMLElement | null => root.querySelector<HTMLElement>('[data-testid="memory-new"]');

  const conflicts = (): HTMLElement[] => [...root.querySelectorAll<HTMLElement>('[data-testid="conflict"]')];
  const boxes = (): HTMLInputElement[] => [...root.querySelectorAll<HTMLInputElement>('[data-testid="conflict"] input')];

  /** Answers the list of the Proposte tab, with the age of the card. */
  async function answerProposals(age: string, ...items: readonly Proposal[]): Promise<void> {
    const fields = [{ path: 'identity.age', mode: 'replace', current: age, locked: false }];
    backend.expectOne(isProposals).flush({ items, fields });
    await settle();
  }

  const proposals = (): HTMLElement[] => [...root.querySelectorAll<HTMLElement>('[data-testid="proposal"]')];

  const cards = (): HTMLElement[] => [...root.querySelectorAll<HTMLElement>('[data-testid="memory-card"]')];

  /** Opens the screen for character c1 and answers the chat list, the settings and the first page of memories. */
  async function open(items: readonly MemoryItem[], diagnosticMode = false): Promise<void> {
    fixture.componentRef.setInput('id', 'c1');
    fixture.detectChanges();
    backend.expectOne(CHATS).flush({ items: [CHAT] });
    backend.expectOne('/api/v1/settings').flush({ 'app.diagnostic_mode': diagnosticMode });
    backend.expectOne(isMemories).flush({ items, next_cursor: null });
    await settle();
  }

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([
          { path: 'characters/:id', component: Stub },
          { path: 'characters/:id/edit', component: Stub },
          { path: 'chats/:conversationId', component: Stub },
        ]),
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(MemoryStudioScreen);
    root = fixture.nativeElement as HTMLElement;
  });

  afterEach(() => {
    backend.verify();
  });

  it('labels both memories of an unresolved contradiction and shows sources and history on request (T-MEM-11, T-MEM-08)', async () => {
    const rossi = memory('rossi', {
      content: 'Lavora allo Studio Rossi.',
      status: 'uncertain',
      conflict_group_id: 'g1',
      version: 3,
    });
    const bianchi = memory('bianchi', { content: 'Lavora allo Studio Bianchi.', status: 'uncertain', conflict_group_id: 'g1' });
    await open([rossi, bianchi]);

    expect(cards().map((card) => card.textContent)).toEqual([
      expect.stringContaining('Incerto'),
      expect.stringContaining('Incerto'),
    ]);
    for (const card of cards()) {
      expect(card.textContent).toContain('Contraddice un altro ricordo');
      expect(card.textContent).toContain('Affidabilità 95%');
      expect(card.textContent).toContain('Dichiarato');
    }

    await click(cards()[0] as HTMLElement, 'Fonti e cronologia');
    const detail: MemoryDetail = {
      ...rossi,
      sources: [{ message_id: 'm1', conversation_id: 'chat1', seq: 1, author: 'user', excerpt: 'Oggi ho iniziato allo Studio Rossi.', valid: true }],
      conflict: [{ id: 'bianchi', content: bianchi.content, status: 'uncertain', provenance: 'stated', confidence: 0.95 }],
    };
    backend.expectOne('/api/v1/memories/rossi').flush(detail);
    backend.expectOne('/api/v1/memories/rossi/revisions').flush({
      items: [
        {
          version: 2,
          actor: 'extraction',
          reason: 'contradiction',
          created_at: '2026-11-07T10:00:00.000Z',
          content: 'Lavora allo Studio Rossi.',
          status: 'active',
          provenance: 'stated',
          confidence: 0.95,
          importance: 3,
        },
        {
          version: 1,
          actor: 'extraction',
          reason: 'repeated',
          created_at: '2026-10-07T10:00:00.000Z',
          content: 'Lavora allo Studio Rossi.',
          status: 'active',
          provenance: 'stated',
          confidence: 0.95,
          importance: 2,
        },
      ],
    });
    await settle();

    const details = root.querySelector('[data-testid="memory-details"]')?.textContent ?? '';
    expect(details).toContain('Messaggio 1');
    expect(details).toContain('Oggi ho iniziato allo Studio Rossi.');
    expect(details).toContain('In contrasto con');
    expect(details).toContain('Lavora allo Studio Bianchi.');
    expect(details).toContain('Versione 1');
    expect(details).toContain('Contraddizione');
    expect(details).toContain('Ripetuto da te');
    expect(details).toContain('Diceva: Lavora allo Studio Rossi.');
  });

  it('lists the groups that the character has left, and says so (T-GRP-21)', async () => {
    const person = (id: string, name: string, place: number, leftSeq: number | null): object => ({
      character_id: id,
      first_name: name,
      name,
      avatar_url: null,
      place,
      joined_seq: 0,
      left_seq: leftSeq,
    });
    const present = [person('c2', 'Alba', 0, null), person('c3', 'Chiara', 1, null)];
    const mine = person('c1', 'Dario', 2, null);
    const gone = person('c1', 'Dario', 2, 9);
    fixture.componentRef.setInput('id', 'c1');
    fixture.detectChanges();
    backend.expectOne(CHATS).flush({
      items: [
        CHAT,
        { id: 'chat2', title: 'Alba, Chiara, Dario', character_id: 'c2', members: [...present, mine], past_members: [] },
        { id: 'chat3', title: 'Alba, Chiara', character_id: 'c2', members: present, past_members: [gone] },
      ],
    });
    backend.expectOne('/api/v1/settings').flush({ 'app.diagnostic_mode': false });
    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });
    await settle();
    expect([...root.querySelectorAll('#memory-conversation option')].map((option) => option.textContent?.trim())).toEqual([
      'Tutte le conversazioni',
      'Dario',
      'Alba, Chiara, Dario',
      'Alba, Chiara (non è più nel gruppo)',
    ]);
  });

  it('shows only the memory a chat named, and all of them on request (T-MSG-21)', async () => {
    fixture.componentRef.setInput('memory', 'old');
    fixture.componentRef.setInput('id', 'c1');
    fixture.detectChanges();
    backend.expectOne(CHATS).flush({ items: [CHAT] });
    backend.expectOne('/api/v1/settings').flush({ 'app.diagnostic_mode': false });
    backend.expectOne('/api/v1/memories/old').flush({ ...memory('old', { status: 'superseded' }), sources: [], conflict: [] });
    await settle();
    expect(cards()).toHaveLength(1);
    expect(cards()[0]?.textContent).toContain('Ricordo old');
    expect(root.querySelector('.filters')?.hasAttribute('hidden')).toBe(true);

    await click(root, 'Mostra tutti i ricordi');
    backend.expectOne(isMemories).flush({ items: [memory('a'), memory('b')], next_cursor: null });
    await settle();
    expect(cards()).toHaveLength(2);
    expect(root.querySelector('.filters')?.hasAttribute('hidden')).toBe(false);
  });

  it('leads from an uncertain memory to its contradiction, where the user ticks the true one (T-MEM-26)', async () => {
    const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
    const rossi = doubted('rossi', 'Lavora allo Studio Rossi.', 1);
    const bianchi = doubted('bianchi', 'Lavora allo Studio Bianchi.', 5, { locked: true });
    await open([memory('certain'), rossi, memory('proposal', { status: 'uncertain', kind: 'identity_candidate' })]);
    const names = cards().map((card) => [...card.querySelectorAll('button')].map((button) => button.textContent?.trim()));
    expect(names.map((found) => [found.includes('Conferma'), found.includes('Risolvi')])).toEqual([
      [true, false],
      [false, true],
      [false, false],
    ]);

    await click(cards()[1] as HTMLElement, 'Risolvi');
    await answerConflicts([rossi, bianchi]);
    expect(document.activeElement?.id).toBe('conflict-rossi');
    expect(conflicts()).toHaveLength(1);
    const shown = conflicts()[0] as HTMLElement;
    for (const text of ['Studio Rossi', 'Messaggio 1', 'Studio Bianchi', 'Messaggio 5', 'Incerto', 'Bloccato']) {
      expect(shown.textContent).toContain(text);
    }
    expect(shown.textContent).toContain('Gli altri diventano smentiti e non arrivano più al personaggio.');
    expect(buttonIn(shown, 'Conferma la scelta').disabled).toBe(true);

    boxes()[1]?.click();
    await settle();
    expect(boxes().map((box) => box.checked)).toEqual([false, true]);
    await click(shown, 'Conferma la scelta');
    const body = await acceptChoice('rossi', [memory('bianchi', { provenance: 'user_confirmed' })]);
    expect(body).toEqual({ keep: ['bianchi'], refute: ['rossi'] });
    expect(root.textContent).toContain('Nessun ricordo in dubbio.');
    expect(announce).toHaveBeenCalledWith('Scelta salvata.');
    expect(document.activeElement?.id).toBe('conflicts-title');
  });

  it('keeps every memory the user ticks, and asks again when the contradiction changed (T-MEM-26)', async () => {
    const pair = [doubted('gatto', 'Ha un gatto.', 1), doubted('cane', 'Ha un cane.', 3)];
    await open([]);
    await openConflicts(pair);

    boxes().forEach((box) => box.click());
    await settle();
    await click(root, 'Conferma la scelta');
    const refused = backend.expectOne('/api/v1/memories/gatto/resolve');
    expect(refused.request.body).toEqual({ keep: ['gatto', 'cane'], refute: [] });
    refused.flush({ code: 'CONFLICT', detail: 'Sono cambiati.' }, { status: 409, statusText: 'Conflict' });
    await settle();
    await answerConflicts([...pair, doubted('pesce', 'Ha un pesce.', 5)]);
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('Sono cambiati.');
    expect(document.activeElement?.id).toBe('conflict-gatto');
    expect(boxes().map((box) => box.checked)).toEqual([false, false, false]);
    expect(buttonIn(root, 'Conferma la scelta').disabled).toBe(true);

    boxes().forEach((box) => box.click());
    await settle();
    await click(root, 'Conferma la scelta');
    expect(await acceptChoice('gatto', [])).toEqual({ keep: ['gatto', 'cane', 'pesce'], refute: [] });
    expect(root.querySelector('[role="alert"]')).toBeNull();
  });

  it('lets the user say that no memory of a contradiction is true, after a confirmation (T-MEM-26)', async () => {
    const pair = [doubted('gatto', 'Ha un gatto.', 1), doubted('cane', 'Ha un cane.', 3)];
    await open([]);
    await openConflicts(pair, [doubted('sola', 'Vive a Genova.', 5)]);
    const shown = conflicts()[0] as HTMLElement;

    boxes()[0]?.click();
    await settle();
    await click(shown, 'Nessuno è vero');
    expect(shown.textContent).toContain('Segnarli tutti come smentiti?');
    expect(conflicts()[1]?.textContent).not.toContain('Segnarlo come smentito?');
    await click(shown, 'Annulla');
    expect(shown.textContent).not.toContain('Segnarli tutti come smentiti?');
    backend.expectNone('/api/v1/memories/gatto/resolve');

    await click(shown, 'Nessuno è vero');
    await click(shown, 'Sì, nessuno è vero');
    expect(await acceptChoice('gatto', [])).toEqual({ keep: [], refute: ['gatto', 'cane'] });
  });

  it('settles a memory alone in its doubt, and asks before marking it as not true (T-MEM-26)', async () => {
    const alone = doubted('sola', 'Vive a Genova.', 1);
    const other = doubted('altra', 'Vive a Torino.', 3, { conflict_group_id: null });
    await open([]);
    await openConflicts([alone], [other]);
    expect(boxes()).toEqual([]);

    await click(conflicts()[0] as HTMLElement, 'Non è vero');
    expect(conflicts()[0]?.textContent).toContain('Segnarlo come smentito?');
    await click(conflicts()[0] as HTMLElement, 'Annulla');
    backend.expectNone('/api/v1/memories/sola/resolve');
    await click(conflicts()[0] as HTMLElement, 'Non è vero');
    await click(conflicts()[0] as HTMLElement, 'Sì, non è vero');
    expect(await acceptChoice('sola', [])).toEqual({ keep: [], refute: ['sola'] });

    await openConflicts([other]);
    await click(conflicts()[0] as HTMLElement, 'È vero');
    expect(await acceptChoice('altra', [])).toEqual({ keep: ['altra'], refute: [] });
  });

  it('lets the user leave the screen while Risolvi or a choice waits for the server (T-MEM-26)', async () => {
    const alone = doubted('sola', 'Vive a Genova.', 1);
    const conflictsAnswer = { items: [{ conversation_id: 'chat1', memories: [alone] }] };
    const screen = fixture.componentInstance as unknown as { openConflict(): Promise<void>; settle(): Promise<void> };
    const opening = vi.spyOn(screen, 'openConflict');
    const settling = vi.spyOn(screen, 'settle');
    await open([alone]);
    await click(cards()[0] as HTMLElement, 'Risolvi');
    const conflictsRead = backend.expectOne(isConflicts);
    await click(root, 'Conflitti');
    await answerConflicts([alone]);
    await click(conflicts()[0] as HTMLElement, 'È vero');
    const choice = backend.expectOne('/api/v1/memories/sola/resolve');

    fixture.destroy();
    conflictsRead.flush(conflictsAnswer);
    choice.flush(null, { status: 204, statusText: 'No Content' });
    await new Promise((resolve) => setTimeout(resolve));
    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });
    backend.expectOne(isConflicts).flush({ items: [] });

    await expect(opening.mock.results[0]?.value).resolves.toBeUndefined();
    await expect(settling.mock.results[0]?.value).resolves.toBeUndefined();
  });

  it('leads from a proposal in Ricordi to its card, and applies it to the profile (T-CON-12)', async () => {
    const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
    const applied = memory('p0', { kind: 'identity_candidate', status: 'superseded' });
    await open([memory('certain'), older('p1').memory, applied]);
    const names = cards().map((card) => [...card.querySelectorAll('button')].map((button) => button.textContent?.trim()));
    expect(names.map((found) => [found.includes('Conferma'), found.includes('Vai alle proposte')])).toEqual([
      [true, false],
      [false, true],
      [false, false],
    ]);
    expect(cards()[2]?.textContent).toContain('Applicata al profilo');

    await click(cards()[1] as HTMLElement, 'Vai alle proposte');
    await answerProposals('34', older('p1'), older('p2'));
    expect(document.activeElement?.id).toBe('proposal-p1');
    const shown = proposals()[0] as HTMLElement;
    for (const text of ['Dario ha 40 anni.', 'Messaggio 5', 'Ora: 34']) {
      expect(shown.textContent).toContain(text);
    }
    expect(shown.querySelector('a[href="/characters/c1/edit"]')?.textContent).toContain('Apri la scheda');

    await click(shown, 'Applica al profilo');
    const post = backend.expectOne('/api/v1/memories/p1/apply-to-profile');
    expect(post.request.body).toEqual({ field: 'identity.age', value: '40', photo_tag: null, current: '34' });
    post.flush({ character_id: 'c1', version_no: 3, changed: true });
    await settle();
    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });
    await answerProposals('40', older('p2'));
    expect(root.querySelector('[data-testid="proposal-notice"]')?.textContent).toContain('Scheda aggiornata alla versione 3.');
    expect(announce).toHaveBeenCalledWith('Scheda aggiornata alla versione 3.');
    expect(document.activeElement?.id).toBe('proposals-title');

    await click(proposals()[0] as HTMLElement, 'Applica al profilo');
    backend
      .expectOne('/api/v1/memories/p2/apply-to-profile')
      .flush({ character_id: 'c1', version_no: 3, changed: false });
    await settle();
    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });
    await answerProposals('40');
    expect(root.textContent).toContain('La scheda diceva già così.');
    expect(root.textContent).toContain('Nessuna proposta per la scheda.');
  });

  it('shows a refusal in the card of its proposal, with the card of the character as it is now (T-CON-12)', async () => {
    await open([]);
    await click(root, 'Proposte');
    await answerProposals('34', older('p1'), older('p2'));

    await click(proposals()[1] as HTMLElement, 'Applica al profilo');
    backend
      .expectOne('/api/v1/memories/p2/apply-to-profile')
      .flush({ code: 'CONFLICT', detail: 'La scheda è cambiata.' }, { status: 409, statusText: 'Conflict' });
    await settle();
    await answerProposals('38', older('p1'), older('p2'));
    expect(proposals()[1]?.querySelector('[role="alert"]')?.textContent).toContain('La scheda è cambiata.');
    expect(proposals()[1]?.textContent).toContain('Ora: 38');
    expect(root.querySelectorAll('[role="alert"]')).toHaveLength(1);
    expect(document.activeElement?.id).toBe('proposal-p2');

    await click(proposals()[1] as HTMLElement, 'Applica al profilo');
    backend
      .expectOne('/api/v1/memories/p2/apply-to-profile')
      .flush({ code: 'CONFLICT', detail: 'Già chiusa.' }, { status: 409, statusText: 'Conflict' });
    await settle();
    await answerProposals('38', older('p1'));
    expect(proposals()[0]?.querySelector('[role="alert"]')).toBeNull();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('Già chiusa.');
    expect(document.activeElement?.id).toBe('proposals-title');
  });

  it('ignores a proposal after a confirmation (T-CON-12)', async () => {
    await open([]);
    await click(root, 'Proposte');
    await answerProposals('34', older('p1'));

    await click(proposals()[0] as HTMLElement, 'Ignora');
    expect(proposals()[0]?.textContent).toContain('Ignorare questa proposta?');
    await click(proposals()[0] as HTMLElement, 'Annulla');
    backend.expectNone('/api/v1/memories/p1');
    await click(proposals()[0] as HTMLElement, 'Ignora');
    await click(proposals()[0] as HTMLElement, 'Sì, ignora');
    const removal = backend.expectOne('/api/v1/memories/p1');
    expect(removal.request.method).toBe('DELETE');
    removal.flush(null, { status: 204, statusText: 'No Content' });
    await settle();
    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });
    await settle();
    await answerProposals('34');
    expect(root.textContent).toContain('Proposta ignorata.');
    expect(document.activeElement?.id).toBe('proposals-title');
  });

  it('edits a memory only with a valid text, and deletes it after a confirmation', async () => {
    await open([memory('a', { content: 'Ama il mare.' })]);
    const card = cards()[0] as HTMLElement;

    await click(card, 'Modifica');
    const field = root.querySelector<HTMLTextAreaElement>('#memory-text-a');
    expect(field?.value).toBe('Ama il mare.');
    (field as HTMLTextAreaElement).value = '  ';
    field?.dispatchEvent(new Event('input', { bubbles: true }));
    await click(card, 'Salva');
    expect(root.textContent).toContain('Il testo deve avere tra 1 e 280 caratteri.');
    backend.expectNone('/api/v1/memories/a');

    (field as HTMLTextAreaElement).value = 'Ama il lago.';
    field?.dispatchEvent(new Event('input', { bubbles: true }));
    await click(card, 'Salva');
    const patch = backend.expectOne('/api/v1/memories/a');
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ content: 'Ama il lago.', importance: 3 });
    patch.flush({ ...memory('a'), sources: [], conflict: [] });
    await settle();
    backend.expectOne(isMemories).flush({ items: [memory('a', { content: 'Ama il lago.', version: 2 })], next_cursor: null });
    await settle();
    expect(cards()[0]?.textContent).toContain('Ama il lago.');
    expect(root.querySelector('#memory-text-a')).toBeNull();

    await click(cards()[0] as HTMLElement, 'Elimina');
    expect(root.textContent).toContain('Eliminare questo ricordo?');
    backend.expectNone('/api/v1/memories/a');
    await click(cards()[0] as HTMLElement, 'Sì, elimina');
    const removal = backend.expectOne('/api/v1/memories/a');
    expect(removal.request.method).toBe('DELETE');
    removal.flush(null, { status: 204, statusText: 'No Content' });
    await settle();
    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });
    await settle();
    expect(root.textContent).toContain('Non ci sono ricordi con questi filtri.');
  });

  it('adds a memory by hand to the chosen chat (P21.13)', async () => {
    const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
    await open([]);
    expect(buttonIn(root, 'Aggiungi ricordo').disabled).toBe(true);
    expect(root.textContent).toContain('Per aggiungere un ricordo scegli prima una conversazione in alto.');
    await chooseChat('chat1');
    expect(root.textContent).not.toContain('scegli prima una conversazione');

    await click(root, 'Aggiungi ricordo');
    expect(document.activeElement?.id).toBe('memory-text-new');
    const kinds = [...root.querySelectorAll<HTMLOptionElement>('#memory-new-kind option')].map((option) => option.value);
    expect(kinds).toHaveLength(8);
    expect(kinds).not.toContain('identity_candidate');
    await click(root, 'Aggiungi');
    expect(newMemory()?.textContent).toContain('Il testo deve avere tra 1 e 280 caratteri.');
    backend.expectNone(isMemories);

    change('#memory-text-new', ' Marco ha promesso una cena. ', 'input');
    change('#memory-new-kind', 'promise', 'change');
    change('#memory-importance-new', '5', 'change');
    await click(root, 'Aggiungi');
    const refused = backend.expectOne(isMemories);
    const place = { conversation_id: 'chat1', character_id: 'c1' };
    const body = { ...place, content: 'Marco ha promesso una cena.', kind: 'promise', importance: 5 };
    expect([refused.request.method, refused.request.body]).toEqual(['POST', body]);
    refused.flush({ code: 'CONFLICT', detail: 'Esiste già.' }, { status: 409, statusText: 'Conflict' });
    await settle();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('Esiste già.');
    expect(document.activeElement?.id).toBe('memory-text-new');

    await click(root, 'Aggiungi');
    const saved = memory('n', { content: body.content, kind: 'promise', provenance: 'user_confirmed' });
    backend
      .expectOne(isMemories)
      .flush({ ...saved, sources: [], conflict: [] }, { status: 201, statusText: 'Created' });
    await settle();
    backend.expectOne(isMemories).flush({ items: [saved], next_cursor: null });
    await settle();
    expect(newMemory()).toBeNull();
    expect(root.querySelector('[role="alert"]')).toBeNull();
    expect(cards()[0]?.textContent).toContain('Marco ha promesso una cena.');
    expect(root.querySelector('[data-testid="memory-added"]')?.textContent).toContain('Ricordo aggiunto.');
    expect(announce).toHaveBeenCalledWith('Ricordo aggiunto. Se non lo vedi, lo nascondono i filtri o la ricerca.');
    expect(document.activeElement?.id).toBe('memory-add');
  });

  it('keeps a new memory being written while the chat changes, and drops it on Annulla or for an edit (P21.13)', async () => {
    await open([]);
    await chooseChat('chat1');
    await click(root, 'Aggiungi ricordo');
    change('#memory-text-new', 'Marco ama il mare.', 'input');
    await chooseChat('', [memory('a', { content: 'Ha un gatto.' })]);
    expect(root.querySelector<HTMLTextAreaElement>('#memory-text-new')?.value).toBe('Marco ama il mare.');
    expect(buttonIn(root, 'Aggiungi').disabled).toBe(true);
    await click(newMemory() as HTMLElement, 'Annulla');
    expect(newMemory()).toBeNull();
    expect(document.activeElement?.id).toBe('memories-title');

    await chooseChat('chat1', [memory('a', { content: 'Ha un gatto.' })]);
    await click(root, 'Aggiungi ricordo');
    expect(root.querySelector<HTMLTextAreaElement>('#memory-text-new')?.value).toBe('');
    await click(newMemory() as HTMLElement, 'Annulla');
    expect(document.activeElement?.id).toBe('memory-add');

    await click(root, 'Aggiungi ricordo');
    await click(cards()[0] as HTMLElement, 'Modifica');
    expect(newMemory()).toBeNull();
    expect(root.querySelector<HTMLTextAreaElement>('#memory-text-a')?.value).toBe('Ha un gatto.');
  });

  it('shows the relationship in words first, with numbers only in the advanced section, and the events and summaries', async () => {
    await open([]);
    await click(root, 'Rapporto');
    expect(root.textContent).toContain('Scegli una conversazione per vedere questa sezione.');

    const select = root.querySelector<HTMLSelectElement>('#memory-conversation') as HTMLSelectElement;
    select.value = 'chat1';
    select.dispatchEvent(new Event('change', { bubbles: true }));
    await settle();
    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });
    await settle();
    backend.expectOne('/api/v1/conversations/chat1/relationship?character_id=c1').flush({
      written: true,
      description: 'vi siete appena conosciuti, è prudente con te',
      narrative: '',
      expectations: '',
      boundaries: '',
      emotional_state: null,
      current_topic: null,
      open_threads: [],
      goals: [],
      narrative_changes: [],
      recent_events: [],
      bands: { familiarity: 'vi siete appena conosciuti', trust: 'è prudente con te', confidence: 'parla poco di sé', tension: 'nessuna tensione' },
      values: { familiarity: 10, trust: 22, confidence: 10, tension: 0 },
    });
    backend.expectOne('/api/v1/conversations/chat1/relationship/history?character_id=c1').flush({
      items: [
        {
          id: 'h1',
          event_kind: 'relationship_change',
          dimension: 'trust',
          delta: 2,
          value_before: '20',
          value_after: '22',
          reason: 'Si confida.',
          status: 'applied',
          created_at: '2026-11-07T10:00:00.000Z',
          sources: [{ message_id: 'm5', conversation_id: 'chat1', seq: 5, author: 'user', excerpt: 'Sono stanchissima.', valid: true }],
        },
      ],
    });
    await settle();
    expect(root.querySelector('[data-testid="relationship-description"]')?.textContent).toContain('vi siete appena conosciuti');
    const history = root.querySelector('[data-testid="state-history"]')?.textContent ?? '';
    expect(history).toContain('Si confida.');
    expect(history).toContain('Messaggio 5');
    expect(root.querySelector('details')?.textContent).toContain('Valori numerici (avanzato)');

    await click(root, 'Eventi');
    const episodes = backend.expectOne((request) => request.url === '/api/v1/episodes');
    expect(episodes.request.params.get('conversation_id')).toBe('chat1');
    episodes.flush({
      items: [
        {
          id: 'e1',
          conversation_id: 'chat1',
          title: 'Primo giorno allo Studio Rossi',
          description: 'Racconta il suo primo giorno.',
          occurred_at: '2026-11-07T10:00:00.000Z',
          participants: ['Utente', 'Dario'],
          importance: 3,
          sources: [{ message_id: 'm1', conversation_id: 'chat1', seq: 1, author: 'user', excerpt: 'Ciao!', valid: true }],
          links: [{ direction: 'from', relation: 'causes', episode_id: 'e2', title: 'La festa' }],
        },
      ],
    });
    await settle();
    const episode = root.querySelector('[data-testid="episode"]')?.textContent ?? '';
    expect(episode).toContain('Primo giorno allo Studio Rossi');
    expect(episode).toContain('Con: Utente, Dario');
    expect(episode).toContain('Ha causato: La festa');
    expect(episode).toContain('Messaggio 1');

    await click(root, 'Riassunti');
    backend.expectOne('/api/v1/conversations/chat1/summaries').flush({
      items: [
        {
          id: 's1',
          level: 0,
          from_seq: 1,
          to_seq: 40,
          version: 2,
          status: 'active',
          text: 'Parlano del nuovo lavoro.',
          content: { events: ['Ha iniziato un lavoro.'], source_seqs: [1, 3] },
          token_count: 12,
          created_at: '2026-11-07T10:00:00.000Z',
        },
      ],
    });
    await settle();
    const summary = root.querySelector('[data-testid="summary"]')?.textContent ?? '';
    expect(summary).toContain('Messaggi da 1 a 40');
    expect(summary).toContain('Versione 2');
    expect(summary).toContain('Ha iniziato un lavoro.');
    expect(summary).toContain('Messaggi di origine: 1, 3');
  });

  it('draws no Diagnostica tab while diagnostic mode is off', async () => {
    await open([memory('a')]);

    const labels = [...root.querySelectorAll('.tab')].map((tab) => tab.textContent?.trim());
    expect(labels).toEqual(['Ricordi', 'Conflitti', 'Eventi', 'Rapporto', 'Riassunti', 'Proposte']);
  });

  it('shows the stored assembly of a chosen reply: budgets, blocks, memories with score parts, summaries and prompt', async () => {
    await open([], true);
    expect([...root.querySelectorAll('.tab')].map((tab) => tab.textContent?.trim())).toContain('Diagnostica');

    const select = root.querySelector<HTMLSelectElement>('#memory-conversation') as HTMLSelectElement;
    select.value = 'chat1';
    select.dispatchEvent(new Event('change', { bubbles: true }));
    await settle();
    backend.expectOne(isMemories).flush({ items: [], next_cursor: null });
    await settle();

    await click(root, 'Diagnostica');
    backend.expectOne('/api/v1/conversations/chat1/diagnostics').flush({
      items: [
        {
          message_id: 'm2',
          seq: 2,
          excerpt: 'Briciola sta bene.',
          token_total: 410,
          context_limit: 8192,
          created_at: '2026-11-07T10:00:00.000Z',
        },
      ],
    });
    await settle();
    expect(root.querySelector('[data-testid="diagnostics"]')).toBeNull();

    const reply = root.querySelector<HTMLSelectElement>('#memory-reply') as HTMLSelectElement;
    expect(reply.textContent).toContain('Messaggio 2: Briciola sta bene.');
    reply.value = 'm2';
    reply.dispatchEvent(new Event('change', { bubbles: true }));
    await settle();
    const assembly = {
      message_id: 'm2',
      token_total: 410,
      context_limit: 8192,
      blocks: { global: 261, identity: 5, communication: 36, persona: 21, lore_constant: 18, scenario: 0, summary: 20, profile: 33, history: 30, state: 0, memories: 14, lore_activated: 12, anchor: 37, current: 7 },
      budgets: { context_limit: 8192, reply_reserve: 120, safety_margin: 64, available: 8008, memory_target: 900, summary_target: 600 },
      notes: ['Evita le ripetizioni.'],
      reductions: ['quotes', 'examples', 'lore_activated', 'persona', 'profile', 'lore_constant'],
      gaps: [[3, 7]],
      history_count: 4,
      current_truncated: false,
      memories: [
        {
          id: 'mem1',
          type: 'memory',
          kind: 'character_fact',
          status: 'active',
          label: '[sicuro]',
          place: 'recalled',
          quoted: true,
          score: 0.8123,
          token_cost: 14,
          parts: { fts: 0.9, importance: 0.8, recency: 1, topic: 0, kind: 0.5, confidence: 1, status_factor: 1, locked_bonus: 0, previous_bonus: 0.05 },
          content: 'Ha un gatto di nome Briciola.',
          origin_title: null,
        },
        {
          id: 'mem2',
          type: 'memory',
          kind: 'user_fact',
          status: 'active',
          label: '[sicuro]',
          place: 'recalled',
          quoted: false,
          score: 0.5,
          token_cost: 9,
          parts: { fts: 0.5, importance: 0.5, recency: 1, topic: 0, kind: 0.8, confidence: 1, status_factor: 1, locked_bonus: 0, previous_bonus: 0 },
          content: 'Vuole tornare a Genova.',
          origin_title: 'Vacanze',
        },
        {
          id: 'mem3',
          type: 'memory',
          kind: 'user_fact',
          status: 'active',
          label: '',
          place: 'profile',
          quoted: false,
          score: null,
          token_cost: 8,
          parts: {},
          content: 'Lavora come cuoca.',
          origin_title: null,
        },
      ],
      lore_refs: [
        { entry_id: 'e1', book_id: 'b1', content_hash: 'a'.repeat(64), matched_key: 'faro', block: 'lore_activated', status: 'kept', title: 'Il faro', book_name: 'Genova' },
        { entry_id: 'e2', book_id: 'b1', content_hash: 'b'.repeat(64), matched_key: null, block: 'lore_constant', status: 'cut', title: null, book_name: null },
      ],
      summaries: [{ id: 's1', level: 0, from_seq: 1, to_seq: 2, version: 1, status: 'active', token_count: 20 }],
      generation: {
        model: 'Rocinante-X-12B-v1d-Q5_K_M',
        template: 'mistral_v3_tekken',
        context_limit: 8192,
        max_length: 120,
        sampler: { temperature: 0.8, top_k: 0 },
        prompt_tokens: 410,
        reply_tokens: 42,
        generations: 1,
        wait_ms: 3200,
        prompt_ms: 600,
        writing_ms: 1200,
        total_ms: 1900,
      },
      prompt_text: null,
    };
    backend.expectOne('/api/v1/messages/m2/diagnostics').flush(assembly);
    await settle();

    expect(root.querySelector('[data-testid="diagnostics-total"]')?.textContent).toContain('410 token su 8192');
    const budgets = root.querySelector('[data-testid="diagnostics-budgets"]')?.textContent ?? '';
    expect(budgets).toContain('Spazio per il prompt');
    expect(budgets).toContain('8008');
    const blocks = root.querySelector('[data-testid="diagnostics-blocks"]')?.textContent ?? '';
    expect(blocks).toContain('Promemoria finale');
    expect(blocks).toContain('261');
    expect(blocks).toContain("Profilo dell'utente33");
    expect(blocks).toContain('La tua persona21');
    expect(blocks).toContain('Lore sempre attiva18');
    expect(blocks).toContain('Lore attivata dalla conversazione12');
    expect(root.textContent).toContain("Parole dell'utente");
    // Every reduction of the backend has a label: none is drawn by its code.
    expect(root.textContent).not.toMatch(/lore_activated|lore_constant/);
    const [memoryCard, sharedCard, profileCard] = root.querySelectorAll('[data-testid="diagnostics-memory"]');
    expect(memoryCard?.textContent).toContain('Ha un gatto di nome Briciola.');
    expect(memoryCard?.textContent).toContain('[sicuro]');
    expect(memoryCard?.textContent).toContain('Punteggio 0.81');
    expect(memoryCard?.textContent).toContain('Somiglianza col testo');
    expect(memoryCard?.textContent).not.toContain('Dalla chat');
    expect(memoryCard?.textContent).toContain("Con le parole dell'utente");
    expect(sharedCard?.textContent).not.toContain("Con le parole dell'utente");
    expect(sharedCard?.textContent).toContain('Vuole tornare a Genova.');
    expect(sharedCard?.textContent).toContain('Dalla chat «Vacanze»');
    // A fact of the profile was not scored, so its card shows no score and no parts of one.
    expect(profileCard?.textContent).toContain('Lavora come cuoca.');
    expect(profileCard?.textContent).toContain("Nel profilo dell'utente");
    expect(profileCard?.textContent).toContain('8 token');
    expect(profileCard?.textContent).not.toContain('Punteggio');
    expect(profileCard?.querySelector('details')).toBeNull();
    const loreCards = [...root.querySelectorAll('[data-testid="diagnostics-lore-entry"]')].map((card) => card.textContent ?? '');
    expect(root.textContent).toContain('Voci di lore');
    expect(loreCards).toHaveLength(2);
    expect(loreCards[0]).toContain('Il faro');
    expect(loreCards[0]).toContain('Genova');
    expect(loreCards[0]).toContain('Nel prompt');
    expect(loreCards[0]).toContain('Parola chiave: faro');
    expect(loreCards[1]).toContain('Voce eliminata dopo la risposta');
    expect(loreCards[1]).toContain('Tagliata');
    expect(loreCards[1]).toContain('Sempre presente');
    expect(root.querySelectorAll('[data-testid="diagnostics-memory"]')).toHaveLength(3);
    expect(root.querySelector('[data-testid="diagnostics-summaries"]')?.textContent).toContain('Messaggi da 1 a 2');
    expect(root.textContent).toContain('Evita le ripetizioni.');
    expect(root.textContent).toContain('Messaggi non coperti da nessun riassunto: 3–7');
    expect(root.textContent).toContain('Il testo del prompt non è stato conservato');
    expect(root.querySelector('[data-testid="diagnostics-prompt"]')).toBeNull();

    // T-MSG-19: how the reply was made, with the speed worked out from the tokens and the time.
    const made = (): string[] =>
      [...root.querySelectorAll('[data-testid="diagnostics-generation"] dd')].map((value) => value.textContent?.trim() ?? '');
    expect(made().slice(0, 6)).toEqual([
      'Rocinante-X-12B-v1d-Q5_K_M',
      'mistral_v3_tekken',
      'temperature 0,8 · top_k 0',
      '42',
      '35',
      '1',
    ]);
    expect(made().slice(6).map((value) => value.replace(/\s?s$/, ''))).toEqual(['3,2', '0,6', '1,2', '1,9']);

    // A reply written before it was recorded.
    for (const value of ['', 'm2']) {
      reply.value = value;
      reply.dispatchEvent(new Event('change', { bubbles: true }));
      await settle();
    }
    backend.expectOne('/api/v1/messages/m2/diagnostics').flush({ ...assembly, generation: null });
    await settle();
    expect(made()).toEqual([]);
    expect(root.textContent).toContain('Per questa risposta il modello e i tempi non sono registrati');
  });
});
