import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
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

const isList = (request: { url: string }): boolean => request.url === '/api/v1/scenarios';

describe('ScenariosScreen, the persona of a scenario', () => {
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

  /** Shows the screen with one scenario. `personas` null is a list that the server could not read. */
  async function open(stored: Scenario, personas: readonly Persona[] | null): Promise<void> {
    fixture.detectChanges();
    backend.expectOne(isList).flush({ items: [stored] });
    backend.expectOne('/api/v1/characters').flush({ items: [] });
    const read = backend.expectOne('/api/v1/personas?status=active');
    if (personas === null) {
      read.flush({ code: 'INTERNAL', detail: 'Errore.' }, { status: 500, statusText: 'Server Error' });
    } else {
      read.flush({ items: personas });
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

  /** Submits the form, answers the save and the reload after it, and returns the fields that were sent. */
  async function save(method: 'POST' | 'PUT', url: string): Promise<ScenarioFields> {
    root.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
    const request = backend.expectOne((candidate) => candidate.method === method && candidate.url === url);
    const fields = request.request.body as ScenarioFields;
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
});
