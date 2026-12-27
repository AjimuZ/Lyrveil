// The form of a scenario: its persona, which a save never loses, the worlds that a new one is created with, and the texts
// that the text model writes in its blank fields. The names in the texts of the list, and the copy of a scenario.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { Announcer } from '../../core/shell/announcer';
import { LoreBook, ScenarioProposal } from '../lore/lore.model';
import { StoryWriter } from '../lore/story-writer';
import { Persona } from '../personas/persona.model';
import { Scenario, ScenarioFields } from './scenario.model';
import { ScenariosScreen } from './scenarios-screen';

const NOW = '2026-12-26T10:00:00.000Z';

function scenario(id: string, overrides: Partial<Scenario> = {}): Scenario {
  return {
    id,
    title: `Scenario ${id}`,
    description: 'Una sera di pioggia.',
    setting: '',
    opening_message: 'Ciao {{user}}, sei a casa?',
    character_id: null,
    language: null,
    persona_id: null,
    status: 'active',
    created_at: NOW,
    updated_at: NOW,
    ...overrides,
  };
}

function persona(id: string, name: string, isDefault = false): Persona {
  return {
    id,
    name,
    grammatical_gender: 'non_indicato',
    age: null,
    appearance: '',
    about: '',
    is_default: isDefault,
    status: 'active',
    conversation_count: 0,
    created_at: NOW,
    updated_at: NOW,
  };
}

function world(id: string, name: string): LoreBook {
  return {
    id,
    kind: 'world',
    character_id: null,
    name,
    description: '',
    scan_depth: 4,
    token_budget: null,
    status: 'active',
    entry_count: 1,
    created_at: NOW,
    updated_at: NOW,
  };
}

const isList = (request: { url: string }): boolean => request.url === '/api/v1/scenarios';

describe('ScenariosScreen, the form and the copy of a scenario', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<ScenariosScreen>;
  let root: HTMLElement;

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      fixture.detectChanges();
    }
  }

  function button(label: string): HTMLButtonElement {
    const found = [...root.querySelectorAll<HTMLButtonElement>('button')].find((item) => (item.textContent ?? '').trim() === label);
    if (found === undefined) {
      throw new Error(`no button says ${label}`);
    }
    return found;
  }

  function personaField(): HTMLSelectElement | null {
    return root.querySelector<HTMLSelectElement>('#scenario-persona');
  }

  function options(): readonly (string | undefined)[] {
    return [...(personaField()?.options ?? [])].map((option) => option.textContent?.trim());
  }

  function choose(id: string): void {
    const select = personaField();
    if (select === null) {
      throw new Error('no choice of the persona');
    }
    select.value = id;
    select.dispatchEvent(new Event('change', { bubbles: true }));
    fixture.detectChanges();
  }

  /** Shows the screen with one scenario. A null list is one that the server could not read. */
  async function open(
    stored: Scenario,
    personas: readonly Persona[] | null,
    worlds: readonly LoreBook[] | null = [],
    characters: readonly unknown[] = [],
  ): Promise<void> {
    fixture.detectChanges();
    backend.expectOne(isList).flush({ items: [stored] });
    backend.expectOne('/api/v1/characters').flush({ items: characters });
    for (const [url, items] of [
      ['/api/v1/personas?status=active', personas],
      ['/api/v1/lore/worlds?status=active', worlds],
    ] as const) {
      const read = backend.expectOne(url);
      if (items === null) {
        read.flush({ code: 'INTERNAL', detail: 'Errore.' }, { status: 500, statusText: 'Server Error' });
      } else {
        read.flush({ items });
      }
    }
    await settle();
  }

  /** Opens the form of the scenario in the list, whose linked worlds are read with it. */
  async function edit(): Promise<void> {
    button('Modifica').click();
    fixture.detectChanges();
    await vi.waitFor(() => backend.expectOne((request) => request.url === '/api/v1/lore/links').flush({ items: [] }));
    backend.expectOne('/api/v1/lore/worlds?status=active').flush({ items: [] });
    await settle();
  }

  /** Opens the form of a new scenario and writes its title. */
  function newScenario(title: string): void {
    button('Nuovo scenario').click();
    fixture.detectChanges();
    write('scenario-title', title);
  }

  function write(id: string, value: string): void {
    const field = root.querySelector<HTMLInputElement | HTMLTextAreaElement>(`#${id}`);
    if (field === null) {
      throw new Error(`no field ${id}`);
    }
    field.value = value;
    field.dispatchEvent(new Event('input', { bubbles: true }));
    fixture.detectChanges();
  }

  const valueOf = (id: string): string | undefined =>
    root.querySelector<HTMLInputElement | HTMLTextAreaElement>(`#${id}`)?.value;
  const written = (): string | undefined => root.querySelector('[data-testid="scenario-written"]')?.textContent?.trim();

  /** The writer of the open form gets the proposal of the text model. */
  function receive(fields: ScenarioProposal['fields']): void {
    const writer = fixture.debugElement.query(By.directive(StoryWriter)).componentInstance as StoryWriter;
    writer.written.emit({ task: 'scenario', fields });
    fixture.detectChanges();
  }

  function worldChips(): readonly HTMLButtonElement[] {
    return [...root.querySelectorAll<HTMLButtonElement>('form lyr-world-picker button')];
  }

  /** Submits the form, answers the save and the reload after it, and returns what was sent. */
  async function save(method: 'POST' | 'PUT', url: string): Promise<ScenarioFields & { readonly world_ids?: readonly string[] }> {
    root.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
    const request = backend.expectOne((candidate) => candidate.method === method && candidate.url === url);
    const fields = request.request.body as ScenarioFields & { readonly world_ids?: readonly string[] };
    request.flush(scenario('s1', fields));
    await vi.waitFor(() => backend.expectOne(isList).flush({ items: [scenario('s1', fields)] }));
    await settle();
    expect(root.querySelector('form')).toBeNull();
    return fields;
  }

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting(), provideRouter([])] });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(ScenariosScreen);
    root = fixture.nativeElement as HTMLElement;
  });

  afterEach(() => backend.verify());

  it('shows the names in the texts of the list, and the placeholders in the form', async () => {
    const texts = { setting: 'Da {{char}}, di notte.', description: '{{char}} e {{ User }} si scrivono.' };
    const said = (): readonly (string | undefined)[] =>
      ['.inset .clamp', '.excerpt'].map((part) => root.querySelector(part)?.textContent?.trim());
    const mia = { id: 'c1', first_name: 'Mia', full_name: 'Mia Rossi' };
    const personas = [persona('p1', 'Marco', true), persona('p2', 'Marta')];
    await open(scenario('s1', { ...texts, character_id: 'c1', persona_id: 'p2' }), personas, [], [mia]);
    expect(said()).toEqual(['Ambientazione: Da Mia, di notte.', 'Mia e Marta si scrivono.']);
    await edit();
    expect(root.querySelector<HTMLTextAreaElement>('#scenario-description')?.value).toBe(texts.description);
  });

  it('calls a scenario for anybody, and a user without a name, with the words of the app', async () => {
    await open(scenario('s1', { description: '{{char}} e {{user}} si scrivono.' }), null);
    expect(root.querySelector('.excerpt')?.textContent).toBe('Qualsiasi personaggio e Tu si scrivono.');
  });

  it('shows the persona of an edited scenario and sends it back', async () => {
    await open(scenario('s1', { persona_id: 'p2' }), [persona('p1', 'Marco', true), persona('p2', 'Marta')]);
    await edit();
    expect(options()).toEqual(['Quella predefinita', 'Marco', 'Marta']);
    expect(personaField()?.value).toBe('p2');

    const sent = await save('PUT', '/api/v1/scenarios/s1');
    expect(sent.persona_id).toBe('p2');
    expect(sent.opening_message).toBe('Ciao {{user}}, sei a casa?');
  });

  it('keeps an archived persona until another one is chosen', async () => {
    await open(scenario('s1', { persona_id: 'gone' }), [persona('p1', 'Marco', true)]);
    await edit();
    expect(options()).toEqual(['Quella predefinita', 'Marco', 'Persona archiviata']);
    expect(personaField()?.value).toBe('gone');
    choose('p1');
    expect(options()).toContain('Persona archiviata');
    choose('gone');

    expect((await save('PUT', '/api/v1/scenarios/s1')).persona_id).toBe('gone');
  });

  it('does not lose the persona when the personas cannot be read', async () => {
    await open(scenario('s1', { persona_id: 'p2' }), null);
    await edit();
    expect(personaField()).toBeNull();
    expect((await save('PUT', '/api/v1/scenarios/s1')).persona_id).toBe('p2');
  });

  it('gives a new scenario the chosen persona, or none', async () => {
    await open(scenario('s1', { persona_id: 'p2' }), [persona('p1', 'Marco', true), persona('p2', 'Marta')]);
    await edit();
    button('Annulla').click();
    fixture.detectChanges();

    newScenario('Sera al faro');
    expect(personaField()?.value).toBe('');
    expect((await save('POST', '/api/v1/scenarios')).persona_id).toBeNull();

    newScenario('Mattina al porto');
    choose('p2');
    expect((await save('POST', '/api/v1/scenarios')).persona_id).toBe('p2');
  });

  it('creates a scenario with the chosen worlds, and leaves those of a saved one to their own list (T-LOR-11)', async () => {
    await open(scenario('s1'), [], [world('w1', 'Aldara'), world('w2', 'Brume')]);
    newScenario('Sera al faro');
    const hint = root.querySelector('form lyr-world-picker [role="group"]')?.getAttribute('aria-describedby') ?? '';
    expect(root.querySelector(`#${hint}`)?.textContent).toContain('iniziano da questo scenario leggono questi mondi');
    expect(worldChips().map((chip) => chip.textContent?.trim())).toEqual(['Aldara', 'Brume']);
    worldChips()[1]?.click();
    fixture.detectChanges();
    expect(worldChips().map((chip) => chip.getAttribute('aria-pressed'))).toEqual(['false', 'true']);
    expect((await save('POST', '/api/v1/scenarios')).world_ids).toEqual(['w2']);

    // The next new scenario starts without the choice of the last one.
    newScenario('Mattina al porto');
    expect(worldChips().map((chip) => chip.getAttribute('aria-pressed'))).toEqual(['false', 'false']);
    button('Annulla').click();
    fixture.detectChanges();

    await edit();
    expect(worldChips()).toHaveLength(0);
    expect(root.querySelector('lyr-world-links')).not.toBeNull();
    expect(await save('PUT', '/api/v1/scenarios/s1')).not.toHaveProperty('world_ids');
  });

  it('asks the text model for the blank fields, in the language of the character (T-LOR-17)', async () => {
    await open(scenario('s1'), [], [], [{ id: 'c1', full_name: 'Alba Neri', primary_language: 'fr' }]);
    button('Nuovo scenario').click();
    fixture.detectChanges();
    expect(document.activeElement?.id).toBe('scenario-form-title');
    // Nothing to start from yet: a description or a field with a text is needed.
    expect(button('Scrivi i campi vuoti').disabled).toBe(true);
    write('scenario-title', 'Il faro');
    expect(button('Scrivi i campi vuoti').disabled).toBe(false);
    const character = root.querySelector<HTMLSelectElement>('#scenario-character');
    if (character !== null) {
      character.value = 'c1';
      character.dispatchEvent(new Event('change', { bubbles: true }));
    }
    write('scenario-story-text', 'Si scrivono da un mese.');
    button('Scrivi i campi vuoti').click();
    const request = backend.expectOne('/api/v1/scenarios/drafts');
    expect(request.request.body).toEqual({
      description: 'Si scrivono da un mese.',
      language: 'fr',
      character_id: 'c1',
      current: { title: 'Il faro', description: '', setting: '', opening_message: '' },
    });
    request.flush({ code: 'CONFLICT', detail: 'Troppe richieste in coda: riprova tra poco.' }, { status: 409, statusText: 'Conflict' });
    await settle();
    expect(root.querySelector('lyr-story-writer [role="alert"]')?.textContent).toContain('Troppe richieste in coda');

    for (const field of ['description', 'setting', 'opening']) {
      write(`scenario-${field}`, 'Scritto da me.');
    }
    expect(button('Scrivi i campi vuoti').disabled).toBe(true);
    expect(root.querySelector('#scenario-story-hint')?.textContent).toContain('Tutti i campi hanno già un testo.');
  });

  it('fills only the fields that are still blank when the texts arrive, and saves them corrected (T-LOR-17)', async () => {
    await open(scenario('s1'), []);
    newScenario('Il faro');
    // Written while the model was writing.
    write('scenario-setting', 'Una sera di vento.');
    receive({ description: 'Si scrivono da un mese.', setting: 'Un mattino.', opening_message: 'sei a casa?' });
    expect(['title', 'description', 'setting', 'opening'].map((field) => valueOf(`scenario-${field}`))).toEqual([
      'Il faro',
      'Si scrivono da un mese.',
      'Una sera di vento.',
      'sei a casa?',
    ]);
    expect(written()).toBe('Campi scritti dal modello: Descrizione, Messaggio iniziale. Controllali, poi salva lo scenario.');
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(true);

    write('scenario-opening', 'ciao {{user}}, sei a casa?');
    const sent = await save('POST', '/api/v1/scenarios');
    expect([sent.description, sent.setting, sent.opening_message]).toEqual([
      'Si scrivono da un mese.',
      'Una sera di vento.',
      'ciao {{user}}, sei a casa?',
    ]);
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(false);
  });

  it('asks before the texts of the model are lost, and keeps the persona of the scenario (T-LOR-17)', async () => {
    const answer = vi.spyOn(window, 'confirm').mockReturnValue(false);
    await open(scenario('s1', { persona_id: 'p2' }), [persona('p1', 'Marco', true), persona('p2', 'Marta')]);
    await edit();
    receive({ setting: 'Al faro.' });
    expect(window.dispatchEvent(new Event('beforeunload', { cancelable: true }))).toBe(false);
    for (const label of ['Annulla', 'Nuovo scenario', 'Modifica']) {
      button(label).click();
      fixture.detectChanges();
      expect(valueOf('scenario-setting'), label).toBe('Al faro.');
    }
    expect(answer).toHaveBeenCalledTimes(3);
    expect(personaField()?.value).toBe('p2');

    answer.mockReturnValue(true);
    button('Nuovo scenario').click();
    fixture.detectChanges();
    expect(valueOf('scenario-setting')).toBe('');
    expect(written()).toBeUndefined();
    button('Annulla').click();
    fixture.detectChanges();
    expect(root.querySelector('form')).toBeNull();
    expect(answer).toHaveBeenCalledTimes(4);
    answer.mockRestore();
  });

  it('copies a scenario once, puts the copy first and says its title (T-LOR-13)', async () => {
    const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
    await open(scenario('s1'), []);
    button('Duplica').click();
    fixture.detectChanges();
    expect(button('Duplica').disabled).toBe(true);
    button('Duplica').click();
    const copy = scenario('s2', { title: 'Scenario s1 (copia)' });
    backend.expectOne('/api/v1/scenarios/s1/duplicate').flush(copy);
    await vi.waitFor(() => backend.expectOne(isList).flush({ items: [copy, scenario('s1')] }));
    await settle();

    const titles = [...root.querySelectorAll('.card-title')].map((title) => title.textContent);
    expect(titles).toEqual(['Scenario s1 (copia)', 'Scenario s1']);
    expect(announce).toHaveBeenCalledExactlyOnceWith('Scenario duplicato: «Scenario s1 (copia)».');
    expect(button('Duplica').disabled).toBe(false);
  });

  it('shows why a scenario was not copied (T-LOR-13)', async () => {
    const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
    await open(scenario('s1'), []);
    button('Duplica').click();
    backend
      .expectOne('/api/v1/scenarios/s1/duplicate')
      .flush({ code: 'NOT_FOUND', detail: 'Scenario non trovato.' }, { status: 404, statusText: 'Not Found' });
    await vi.waitFor(async () => {
      await settle();
      expect(root.querySelector('.error[role="alert"]')?.textContent).toBe('Scenario non trovato.');
      expect(button('Duplica').disabled).toBe(false);
    });
    expect(announce).not.toHaveBeenCalled();
  });

  it('offers no worlds when they cannot be read, and creates the scenario all the same (T-LOR-11)', async () => {
    await open(scenario('s1'), [], null);
    newScenario('Sera al faro');
    expect(root.querySelector('lyr-world-picker')).toBeNull();
    expect((await save('POST', '/api/v1/scenarios')).world_ids).toEqual([]);
  });
});
