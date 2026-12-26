// The form of a scenario: its persona, which a save never loses, and the worlds that a new one is created with. And the
// copy of a scenario.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { Announcer } from '../../core/shell/announcer';
import { LoreBook } from '../lore/lore.model';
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
  ): Promise<void> {
    fixture.detectChanges();
    backend.expectOne(isList).flush({ items: [stored] });
    backend.expectOne('/api/v1/characters').flush({ items: [] });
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
    const field = root.querySelector<HTMLInputElement>('#scenario-title');
    if (field === null) {
      throw new Error('no title');
    }
    field.value = title;
    field.dispatchEvent(new Event('input', { bubbles: true }));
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
