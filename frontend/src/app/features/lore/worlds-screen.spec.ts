import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { Router, provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { LoreBook, WorldProposal } from './lore.model';
import { StoryWriter } from './story-writer';
import { WorldsScreen } from './worlds-screen';

@Component({ selector: 'lyr-stub', template: '' })
class Stub {}

function world(id: string, overrides: Partial<LoreBook> = {}): LoreBook {
  return {
    id,
    kind: 'world',
    character_id: null,
    name: `Mondo ${id}`,
    description: 'Un regno di mare.',
    scan_depth: 4,
    token_budget: null,
    status: 'active',
    entry_count: 2,
    created_at: '2026-11-27T10:00:00.000Z',
    updated_at: '2026-11-27T10:00:00.000Z',
    ...overrides,
  };
}

const PROPOSAL: WorldProposal = {
  task: 'world',
  name: 'Aldara',
  description: 'Una città di mare avvolta dalla nebbia.',
  entries: [
    { title: 'Il porto', content: 'Il porto dorme sotto la nebbia.', keys: ['porto', 'moli'] },
    { title: 'Il faro', content: 'La luce del faro è spenta.', keys: ['faro'] },
    { title: 'Le campane', content: 'Suonano quando la nebbia si alza.', keys: ['campane'] },
  ],
  description_left_out: false,
  left_out: { blocked: 0, repeated: 1, unusable: 0, keys: 0 },
};

const isList = (request: { url: string }): boolean => request.url === '/api/v1/lore/worlds';

describe('WorldsScreen', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<WorldsScreen>;
  let root: HTMLElement;

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      fixture.detectChanges();
    }
  }

  function button(label: string): HTMLButtonElement {
    const found = [...root.querySelectorAll<HTMLButtonElement>('button')].find(
      (item) => (item.textContent ?? '').trim() === label,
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

  /** Picks a file as a browser does: the hidden input holds it, then `change` fires. */
  function pick(name: string): void {
    const input = root.querySelector<HTMLInputElement>('input[type="file"]');
    if (input === null) {
      throw new Error('no file input');
    }
    const file = new File(['{}'], name, { type: 'application/json' });
    Object.defineProperty(input, 'files', { configurable: true, value: { length: 1, item: () => file } });
    input.dispatchEvent(new Event('change', { bubbles: true }));
  }

  const text = (selector: string): string => root.querySelector(selector)?.textContent?.trim() ?? '';
  const valueOf = (id: string): string | undefined =>
    root.querySelector<HTMLInputElement | HTMLTextAreaElement>(`#${id}`)?.value;

  /** Opens the form, and hands it the proposal that the text model wrote for `asked`. */
  function propose(asked: string): void {
    button('Nuovo mondo').click();
    fixture.detectChanges();
    type('world-story-text', asked);
    receive();
  }

  /** The writer of the open form gets its proposal. */
  function receive(proposal = PROPOSAL): void {
    (fixture.debugElement.query(By.directive(StoryWriter)).componentInstance as StoryWriter).written.emit(proposal);
    fixture.detectChanges();
  }

  function submit(): void {
    root.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
    fixture.detectChanges();
  }

  beforeEach(async () => {
    TestBed.configureTestingModule({
      providers: [provideApi(), provideHttpClientTesting(), provideRouter([{ path: 'worlds/:id', component: Stub }])],
    });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(WorldsScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    backend.expectOne(isList).flush({ items: [world('a'), world('b', { entry_count: 1, description: '' })] });
    await settle();
  });

  afterEach(() => backend.verify());

  it('lists the worlds with how many entries each holds and a link to its editor', () => {
    expect(root.querySelectorAll('.card')).toHaveLength(2);
    expect(text('h1')).toBe('Mondi');
    const first = root.querySelector('.card');
    expect(first?.textContent).toContain('Mondo a');
    expect(first?.textContent).toContain('2 voci');
    expect(first?.querySelector('a')?.getAttribute('href')).toBe('/worlds/a');
    expect(root.querySelectorAll('.card')[1]?.textContent).toContain('1 voce');
  });

  it('starts a chat from an active world only, because no reply reads an archived one (T-LOR-11)', async () => {
    const starts = (): (string | null)[] =>
      [...root.querySelectorAll('.card a')]
        .filter((link) => link.textContent?.trim() === 'Inizia conversazione')
        .map((link) => link.getAttribute('href'));
    expect(starts()).toEqual(['/chats?world=a', '/chats?world=b']);

    button('Archiviati').click();
    backend.expectOne(isList).flush({ items: [world('c', { status: 'archived' })] });
    await settle();
    expect(root.querySelectorAll('.card')).toHaveLength(1);
    expect(starts()).toEqual([]);
  });

  it('shows the validation error of the name in Italian and creates nothing until it is fixed', async () => {
    button('Nuovo mondo').click();
    fixture.detectChanges();
    root.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
    fixture.detectChanges();
    expect(text('#world-name-error')).toBe('Inserisci un nome da 1 a 120 caratteri.');
    backend.expectNone((request) => request.method === 'POST');

    type('world-name', 'Aldara');
    root.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
    const post = backend.expectOne('/api/v1/lore/worlds');
    expect(post.request.body).toEqual({ name: 'Aldara', description: '', scan_depth: 4, token_budget: null });
    post.flush(world('n', { name: 'Aldara', entry_count: 0 }));
    await vi.waitFor(() => backend.expectOne(isList).flush({ items: [] }));
    await settle();
    expect(TestBed.inject(Router).url).toBe('/worlds/n');
  });

  it('shows the server refusal of the name next to the field and keeps the form open', async () => {
    button('Nuovo mondo').click();
    fixture.detectChanges();
    type('world-name', 'Il regno delle bambine');
    root.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
    backend.expectOne('/api/v1/lore/worlds').flush(
      { code: 'CONTENT_POLICY_BLOCKED', detail: 'Il campo «nome» descrive un minore o un contenuto che l\'app non consente.' },
      { status: 422, statusText: 'Unprocessable Entity' },
    );
    await settle();
    expect(text('#world-name-error')).toContain('«nome»');
    expect(root.querySelector('form')).not.toBeNull();
  });

  it('fills the form with what the text model proposed and saves it as the user corrected it (T-LOR-16)', async () => {
    propose('Una città di mare con la nebbia.');
    expect([valueOf('world-name'), valueOf('world-description')]).toEqual([PROPOSAL.name, PROPOSAL.description]);
    expect(root.querySelectorAll('[data-testid="proposed-entry"]')).toHaveLength(3);
    expect(document.activeElement?.id).toBe('world-form-title');
    expect(root.querySelector('lyr-story-writer')).toBeNull();
    backend.expectNone((request) => request.method === 'POST');

    type('world-name', 'Aldara la grigia');
    type('proposal-1-keys', 'faro, lanterna');
    root.querySelector<HTMLButtonElement>('[aria-label="Togli la voce 3"]')?.click();
    fixture.detectChanges();
    submit();
    const post = backend.expectOne('/api/v1/lore/worlds');
    expect(post.request.body).toEqual({
      name: 'Aldara la grigia',
      description: PROPOSAL.description,
      scan_depth: 4,
      token_budget: null,
      entries: [PROPOSAL.entries[0], { ...PROPOSAL.entries[1], keys: ['faro', 'lanterna'] }],
    });
    // What is on its way cannot be dropped or changed.
    expect(root.querySelectorAll('form :is(input, textarea, button):not(:disabled)')).toHaveLength(0);
    post.flush(world('n', { name: 'Aldara la grigia', entry_count: 2 }));
    await vi.waitFor(() => backend.expectOne(isList).flush({ items: [] }));
    await settle();
    expect(TestBed.inject(Router).url).toBe('/worlds/n');
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(false);
  });

  it('keeps the name and the description that the user wrote before the proposal arrived', () => {
    button('Nuovo mondo').click();
    fixture.detectChanges();
    type('world-name', 'Il mio mondo');
    root.querySelector<HTMLElement>('#world-name')?.focus();
    receive();
    expect([valueOf('world-name'), valueOf('world-description')]).toEqual(['Il mio mondo', PROPOSAL.description]);
    // The user is writing there.
    expect(document.activeElement?.id).toBe('world-name');
  });

  it('says why the description is blank when the text model wrote one that cannot be saved', () => {
    button('Nuovo mondo').click();
    fixture.detectChanges();
    receive({ ...PROPOSAL, description: '', description_left_out: true });
    const field = root.querySelector('#world-description');
    expect(root.querySelector(`#${field?.getAttribute('aria-describedby') ?? ''}`)?.textContent).toContain('non si può salvare');
    type('world-description', 'Scritta da me.');
    expect(field?.hasAttribute('aria-describedby')).toBe(false);
    expect(root.querySelector('#world-description-left-out')).toBeNull();
  });

  it('marks the proposed entry that cannot be saved, before the request and after a refusal', async () => {
    propose('Una città di mare con la nebbia.');
    type('proposal-1-content', '');
    submit();
    expect(text('#proposal-1-content-error')).toBe('Il contenuto non può essere vuoto.');
    expect(document.activeElement?.id).toBe('proposal-1-content');
    backend.expectNone((request) => request.method === 'POST');

    type('proposal-1-content', 'La luce del faro è accesa.');
    submit();
    backend.expectOne('/api/v1/lore/worlds').flush(
      { code: 'VALIDATION_ERROR', detail: 'Voce 1: Il campo «titolo» supera 80 caratteri.' },
      { status: 422, statusText: 'Unprocessable Entity' },
    );
    await settle();
    expect(text('#proposal-0-title-error')).toBe('Il campo «titolo» supera 80 caratteri.');
    expect(document.activeElement?.id).toBe('proposal-0-title');
    expect(root.querySelector('form [role="alert"]')).toBeNull();
    expect(valueOf('world-name')).toBe(PROPOSAL.name);
  });

  it('keeps the form and shows the world that may be there when the answer of the save is lost', async () => {
    propose('Una città di mare con la nebbia.');
    submit();
    backend.expectOne('/api/v1/lore/worlds').error(new ProgressEvent('error'));
    const made = world('n', { name: PROPOSAL.name, entry_count: 3 });
    // The search for the world, then the list.
    await vi.waitFor(() => backend.expectOne((request) => request.params.get('q') === PROPOSAL.name).flush({ items: [made] }));
    await vi.waitFor(() => backend.expectOne(isList).flush({ items: [made] }));
    await settle();
    const told = root.querySelector('form [role="alert"]');
    expect(told?.textContent).toContain(`«${PROPOSAL.name}»`);
    expect(document.activeElement).toBe(told);
    expect(root.querySelector('form a')?.getAttribute('href')).toBe('/worlds/n');
    expect(root.querySelectorAll('[data-testid="proposed-entry"]')).toHaveLength(3);
    expect(TestBed.inject(Router).url).toBe('/');
  });

  it('asks again with the same words after a proposal is discarded', () => {
    propose('Una città di mare con la nebbia.');
    type('world-description', 'Scritta da me.');
    button('Scarta la proposta').click();
    fixture.detectChanges();
    expect([valueOf('world-name'), valueOf('world-description')]).toEqual(['', 'Scritta da me.']);
    expect(root.querySelector('[data-testid="proposed-entry"]')).toBeNull();
    expect(valueOf('world-story-text')).toBe('Una città di mare con la nebbia.');
    expect(document.activeElement?.id).toBe('world-story-text');

    receive();
    expect(root.querySelectorAll('[data-testid="proposed-entry"]')).toHaveLength(3);
    expect(valueOf('world-description')).toBe('Scritta da me.');
  });

  it('asks before a proposal is lost', () => {
    const answer = vi.spyOn(window, 'confirm').mockReturnValue(false);
    const reload = (): boolean => window.dispatchEvent(new Event('beforeunload', { cancelable: true }));
    button('Nuovo mondo').click();
    fixture.detectChanges();
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(false);
    expect(reload()).toBe(true);

    receive();
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(true);
    expect(reload()).toBe(false);
    // The button above the list leaves the open form as it is.
    button('Nuovo mondo').click();
    button('Annulla').click();
    fixture.detectChanges();
    expect(answer).toHaveBeenCalledExactlyOnceWith('Hai modifiche non salvate. Uscire senza salvare?');
    expect(root.querySelectorAll('[data-testid="proposed-entry"]')).toHaveLength(3);

    answer.mockReturnValue(true);
    button('Annulla').click();
    fixture.detectChanges();
    expect(root.querySelector('form')).toBeNull();
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(false);
    expect(reload()).toBe(true);
    answer.mockRestore();
  });

  it('archives a world and deletes another after a confirmation', async () => {
    button('Archivia').click();
    backend.expectOne('/api/v1/lore/books/a/archive').flush(world('a', { status: 'archived' }));
    await vi.waitFor(() => backend.expectOne(isList).flush({ items: [world('b')] }));
    await settle();
    expect(root.querySelectorAll('.card')).toHaveLength(1);

    button('Elimina').click();
    fixture.detectChanges();
    expect(root.textContent).toContain('Eliminare il mondo «Mondo b» con le sue voci?');
    button('Elimina mondo').click();
    const request = backend.expectOne('/api/v1/lore/books/b');
    expect(request.request.method).toBe('DELETE');
    request.flush(null, { status: 204, statusText: 'No Content' });
    await vi.waitFor(() => backend.expectOne(isList).flush({ items: [] }));
    await settle();
    expect(root.textContent).toContain('Non hai mondi attivi.');
  });

  it('asks for the archived tab', async () => {
    button('Archiviati').click();
    const request = backend.expectOne(isList);
    expect(request.request.params.get('status')).toBe('archived');
    request.flush({ items: [] });
    await settle();
    expect(root.textContent).toContain('Non hai mondi archiviati.');
  });

  it('imports a file, says what came in and what the import changed, and links to the world', async () => {
    const opened = vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => undefined);
    button('Importa mondo').click();
    expect(opened).toHaveBeenCalledTimes(1);
    opened.mockRestore();

    pick('aldara.lorebook.json');
    backend.expectOne('/api/v1/lore/worlds/import').flush({
      book: world('n', { name: 'Aldara', entry_count: 3 }),
      report: {
        entries: 3,
        disabled: 1,
        items: [
          { index: 0, title: 'Il faro', reason: 'use_regex', keys: [], detail: 'La voce usa espressioni regolari.' },
          { index: 4, title: '', reason: 'keys_left_out', keys: ['lui', 'lei'], detail: 'Alcune parole restano nel file.' },
        ],
      },
    });
    await vi.waitFor(() => backend.expectOne(isList).flush({ items: [world('n', { name: 'Aldara' })] }));
    await settle();

    expect(text('#world-import-title')).toBe('Mondo «Aldara» importato con 3 voci. 1 voce è disattivata.');
    const findings = [...root.querySelectorAll('.findings li')].map((item) => (item.textContent ?? '').replace(/\s+/g, ' ').trim());
    expect(findings).toEqual([
      'Il faro: La voce usa espressioni regolari.',
      'Voce 5: Alcune parole restano nel file. (lui, lei)',
    ]);
    const report = root.querySelector('[data-testid="world-import"]');
    expect(report?.querySelector('a')?.getAttribute('href')).toBe('/worlds/n');

    button('Chiudi').click();
    fixture.detectChanges();
    expect(root.querySelector('[data-testid="world-import"]')).toBeNull();
  });

  it('shows the reason of a refused file above the list and leaves an open form as it was', async () => {
    button('Nuovo mondo').click();
    fixture.detectChanges();
    type('world-name', 'Aldara');
    pick('altro.json');
    backend
      .expectOne('/api/v1/lore/worlds/import')
      .flush({ code: 'IMPORT_INVALID', detail: 'Il file non è un lorebook.' }, { status: 422, statusText: 'Unprocessable Entity' });
    await settle();

    expect([...root.querySelectorAll('[role="alert"]')].map((item) => item.textContent?.trim())).toEqual([
      'Il file non è un lorebook.',
    ]);
    expect(root.querySelector<HTMLInputElement>('#world-name')?.value).toBe('Aldara');
    expect(root.querySelectorAll('.card')).toHaveLength(2);
  });
});
