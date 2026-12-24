import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { Translator } from '../../core/i18n/translator';
import { emptyModel } from './card-form';
import { CharacterCard } from './card.model';
import { CharacterCreatorScreen, DRAFT_POLL_MS } from './character-creator-screen';
import { DRAFT_KEY, readDraft } from './draft-storage';

@Component({ selector: 'lyr-edit-stub', template: '' })
class EditStub {}

const VOCABULARY = {
  items: [
    { tag: 'red hair', category: 'hair_color', aliases_it: ['capelli rossi', 'rosso'] },
    { tag: 'freckles', category: 'face', aliases_it: ['lentiggini'] },
    { tag: 'scar', category: 'face', aliases_it: ['cicatrice'] },
  ],
};

/** The card of a completed draft job, as the server answers it. */
const DRAFT_CARD: CharacterCard = {
  identity: {
    first_name: 'Dario',
    last_name: null,
    age: 34,
    grammatical_gender: 'maschile',
    narrative_identity: '',
    biography: '',
    occupation: 'Barista',
    interests: [],
    background: '',
    setting: '',
    primary_language: 'it',
  },
  traits: [{ category: 'main_trait', description: 'Calmo.', locked: false }],
  communication: {
    formality: 'informale',
    message_length: 'brevi',
    question_frequency: 'a_volte',
    punctuation: '',
    colloquial_style: '',
    expressiveness: 'media',
    initiative_frequency: 'a_volte',
    address_form: 'tu',
    narration: 'nessuna',
    emoji: 'raramente',
    examples: [],
    recurring_expressions: [],
    avoid: [],
  },
  visual: {
    render_style: 'anime',
    face: '',
    hair: '',
    eyes: '',
    body: '',
    clothing: '',
    accessories: '',
    distinctive_marks: '',
    art_style: '',
    subject_tag: '1boy',
    identity_en: {
      hair_color: null,
      hair_length: null,
      eye_color: null,
      skin: null,
      hairstyle: [],
      face: [],
      body: [],
      marks: [],
      accessories: [],
      style: [],
      extra: [],
    },
    usual_outfit_en: [],
    outfits: [],
    persistent_negative_en: '',
    locked_fields: [],
    seed_policy: 'random',
    base_seed: null,
  },
};

describe('CharacterCreatorScreen', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<CharacterCreatorScreen>;
  let root: HTMLElement;

  /** Waits for the requests and renders until the screen stops changing. */
  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      fixture.detectChanges();
    }
  }

  function input(selector: string): HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement {
    const found = root.querySelector<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>(selector);
    if (found === null) {
      throw new Error(`no control matches ${selector}`);
    }
    return found;
  }

  /** Sets a control as a browser does: `input` then `change`, which is what `selectOption` and typing fire. */
  async function type(selector: string, value: string): Promise<void> {
    const control = input(selector);
    control.value = value;
    control.dispatchEvent(new Event('input', { bubbles: true }));
    control.dispatchEvent(new Event('change', { bubbles: true }));
    control.dispatchEvent(new Event('blur'));
    await settle();
  }

  function button(text: string): HTMLButtonElement {
    const found = [...root.querySelectorAll<HTMLButtonElement>('button')].find((b) => b.textContent?.trim() === text);
    if (found === undefined) {
      throw new Error(`no button says ${text}`);
    }
    return found;
  }

  /** Chooses the realistic style and answers the image models that the choice asks for. */
  async function chooseRealistic(): Promise<void> {
    button('Realistico').click();
    await settle();
    backend.expectOne('/api/v1/settings/models').flush({ active: { realistic_image: 'foto' }, image: [] });
    await settle();
  }

  async function save(): Promise<void> {
    root.querySelector<HTMLButtonElement>('button[type="submit"]')?.click();
    await settle();
  }

  beforeEach(async () => {
    localStorage.removeItem(DRAFT_KEY);
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([{ path: 'characters/:id/edit', component: EditStub }]),
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(CharacterCreatorScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    backend.expectOne('/api/v1/characters/vocabulary').flush(VOCABULARY);
    await settle();
  });

  afterEach(() => {
    localStorage.removeItem(DRAFT_KEY);
    backend.verify();
  });

  it('shows the Italian reason and sends nothing while the age is under 18', async () => {
    await type('#creator-first-name', 'Alba');
    await type('#creator-age', '17');
    await save();

    expect(root.textContent).toContain("L'età deve essere almeno 18.");
    expect(root.textContent).toContain('Alcuni campi non sono validi.');
    backend.expectNone('/api/v1/characters');
  });

  it('creates the character with the card the controls hold', async () => {
    await type('#creator-first-name', 'Nerea');
    await type('#creator-age', '27');
    await type('#creator-gender', 'femminile');
    await type('#creator-hair-color', 'red hair');
    await type('#creator-formality', 'formale');
    expect(button('Anime').getAttribute('aria-pressed')).toBe('true');
    await chooseRealistic();
    expect(button('Anime').getAttribute('aria-pressed')).toBe('false');
    expect(button('Realistico').getAttribute('aria-pressed')).toBe('true');

    // A vocabulary tag is found by its Italian alias and added as a chip.
    await type('#creator-face-tags', 'lentig');
    root.querySelector<HTMLButtonElement>('.suggestion')?.click();
    await settle();
    expect(root.querySelector('.chip')?.textContent).toContain('freckles');

    root.querySelector<HTMLButtonElement>('.tab:nth-child(2)')?.click();
    await settle();
    [...root.querySelectorAll<HTMLButtonElement>('button')].find((b) => b.textContent?.trim() === 'Aggiungi tratto')?.click();
    await settle();
    await type('textarea[id^="creator-trait-description-"]', 'Ironica e puntuale.');

    await save();
    const request = backend.expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters');
    const body = request.request.body as Record<string, Record<string, unknown>>;
    expect(body['identity']).toMatchObject({ first_name: 'Nerea', age: 27, grammatical_gender: 'femminile' });
    expect(body['traits']).toEqual([{ category: 'main_trait', description: 'Ironica e puntuale.', locked: false }]);
    // The gender proposed the subject tag and a formal register proposed Lei, because the user chose neither.
    expect(body['visual']).toMatchObject({
      render_style: 'realistic',
      subject_tag: '1girl',
      identity_en: { hair_color: 'red hair', face: ['freckles'] },
    });
    expect(body['communication']).toMatchObject({ formality: 'formale', address_form: 'lei' });
    request.flush({ id: 'c1' });
    await settle();
  });

  it('starts a new character in the interface language', async () => {
    expect(input('#creator-language').value).toBe('it');

    fixture.destroy();
    await TestBed.inject(Translator).use('en');
    fixture = TestBed.createComponent(CharacterCreatorScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    // The vocabulary may come from the first screen's load: flush a second request only when one is made.
    backend.match('/api/v1/characters/vocabulary').forEach((request) => request.flush(VOCABULARY));
    await settle();

    expect(input('#creator-language').value).toBe('en');
    await TestBed.inject(Translator).use('it');
  });

  it('refuses a reserved outfit key and tells why', async () => {
    root.querySelector<HTMLButtonElement>('.tab:nth-child(4)')?.click();
    await settle();
    [...root.querySelectorAll<HTMLButtonElement>('button')].find((b) => b.textContent?.trim() === 'Aggiungi abito')?.click();
    await settle();
    await type('#creator-outfit-key-0', 'usual');
    expect(root.textContent).toContain('La chiave di un abito non può essere «usual» né «scene».');
  });

  it('fills the form with an assisted draft, lists what the model proposed and saves nothing by itself', async () => {
    await chooseRealistic();
    await type('#creator-assist', 'Un barista di 34 anni, calmo.');
    [...root.querySelectorAll<HTMLButtonElement>('button')].find((b) => b.textContent?.trim() === 'Crea la bozza')?.click();
    await settle();
    const start = backend.expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters/drafts');
    expect(start.request.body).toEqual({ description: 'Un barista di 34 anni, calmo.', character_id: null });
    start.flush({ id: 'j1', kind: 'character_draft', status: 'queued', queue_position: 2 });
    await new Promise((resolve) => setTimeout(resolve));
    await settle();
    expect(root.textContent).toContain('In coda: posizione 2.');

    await new Promise((resolve) => setTimeout(resolve, DRAFT_POLL_MS + 50));
    backend.expectOne('/api/v1/jobs/j1').flush({
      id: 'j1',
      kind: 'character_draft',
      status: 'completed',
      stage: 'run',
      attempt: 1,
      max_attempts: 2,
      queue_position: 0,
      error_code: null,
      error_detail: null,
      result: {
        card: DRAFT_CARD,
        proposed_fields: ['identity.first_name', 'identity.age', 'traits'],
        character_id: null,
        attempts: 1,
      },
    });
    await new Promise((resolve) => setTimeout(resolve));
    await settle();

    expect(input('#creator-first-name').value).toBe('Dario');
    expect(input('#creator-age').value).toBe('34');
    expect(root.textContent).toContain('Campi proposti dal modello: Nome, Età, Personalità.');
    // Each field the model filled is marked beside its label; the others are not.
    expect(input('#creator-first-name').closest('lyr-field')?.textContent).toContain('proposto');
    expect(input('#creator-occupation').closest('lyr-field')?.textContent).not.toContain('proposto');
    // The draft answers with the default style; the one the user chose in the form stays.
    expect(button('Realistico').getAttribute('aria-pressed')).toBe('true');
    expect(root.textContent).toContain('Modifiche non salvate');
    backend.expectNone((r) => r.url === '/api/v1/characters');
  });

  it('shows why a draft failed', async () => {
    await type('#creator-assist', 'Un personaggio.');
    [...root.querySelectorAll<HTMLButtonElement>('button')].find((b) => b.textContent?.trim() === 'Crea la bozza')?.click();
    await settle();
    backend
      .expectOne('/api/v1/characters/drafts')
      .flush({ id: 'j2', kind: 'character_draft', status: 'queued', queue_position: 1 });
    await new Promise((resolve) => setTimeout(resolve, DRAFT_POLL_MS + 50));
    backend.expectOne('/api/v1/jobs/j2').flush({
      id: 'j2',
      kind: 'character_draft',
      status: 'failed',
      stage: 'run',
      attempt: 1,
      max_attempts: 2,
      queue_position: 0,
      error_code: 'STRUCTURED_OUTPUT_INVALID',
      error_detail: "L'età deve essere almeno 18.",
      result: null,
    });
    await new Promise((resolve) => setTimeout(resolve));
    await settle();

    expect(root.querySelector('[role="alert"]')?.textContent).toContain("L'età deve essere almeno 18.");
    expect(input('#creator-first-name').value).toBe('');
  });

  /** The answer of `GET /characters/{id}` for a character with the card above, named `name`. */
  const stored = (id: string, name: string) => ({
    id,
    full_name: name,
    status: 'active',
    is_demo: false,
    current_version_no: 1,
    created_at: '2026-12-17T10:00:00Z',
    updated_at: '2026-12-17T10:00:00Z',
    card: { ...DRAFT_CARD, identity: { ...DRAFT_CARD.identity, first_name: name } },
  });

  it('suggests a new avatar after a save that changed the style, and only after that one', async () => {
    fixture.destroy();
    fixture = TestBed.createComponent(CharacterCreatorScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.componentRef.setInput('id', 'c1');
    fixture.detectChanges();
    (await vi.waitFor(() => backend.expectOne('/api/v1/characters/c1'))).flush(stored('c1', 'Dario'));
    await settle();
    backend.match((request) => request.url.endsWith('/assets')).forEach((request) => request.flush({ items: [] }));
    await settle();

    await chooseRealistic();
    expect(root.textContent).toContain('Modifiche non salvate');
    expect(root.textContent).not.toContain('Hai cambiato lo stile');

    const card = { ...DRAFT_CARD, visual: { ...DRAFT_CARD.visual, render_style: 'realistic' } };
    const answer = async (versionNo: number): Promise<void> => {
      await save();
      const request = backend.expectOne((r) => r.method === 'PUT' && r.url === '/api/v1/characters/c1');
      expect(request.request.body).toMatchObject({ visual: { render_style: 'realistic' } });
      request.flush({ ...stored('c1', 'Dario'), card, current_version_no: versionNo });
      await new Promise((resolve) => setTimeout(resolve));
      await settle();
    };
    await answer(2);
    expect(root.textContent).toContain('Hai cambiato lo stile: le immagini già fatte restano come sono.');

    root.querySelector<HTMLButtonElement>('.tab:nth-child(1)')?.click();
    await settle();
    button("Vai all'avatar").click();
    await settle();
    expect(root.querySelector('#creator-panel-appearance')?.hasAttribute('hidden')).toBe(false);

    await answer(2);
    expect(root.textContent).toContain('Nessuna modifica da salvare.');
    expect(root.textContent).not.toContain('Hai cambiato lo stile');
  });

  it('shows the character of a new address in place of the one on show, as after an import from its header', async () => {
    fixture.destroy();
    fixture = TestBed.createComponent(CharacterCreatorScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.componentRef.setInput('id', 'c1');
    fixture.detectChanges();
    (await vi.waitFor(() => backend.expectOne('/api/v1/characters/c1'))).flush(stored('c1', 'Dario'));
    await settle();
    expect(input('#creator-first-name').value).toBe('Dario');

    fixture.componentRef.setInput('id', 'c2');
    await settle();
    (await vi.waitFor(() => backend.expectOne('/api/v1/characters/c2'))).flush(stored('c2', 'Nerea'));
    await settle();
    expect(input('#creator-first-name').value).toBe('Nerea');
    expect(root.querySelector('.subtitle')?.textContent).toContain('Nerea');
    expect(root.textContent).not.toContain('Modifiche non salvate');
    // The avatar tools of each character read its avatars.
    backend.match((request) => request.url.endsWith('/assets')).forEach((request) => request.flush({ items: [] }));
  });

  it('keeps a local draft of a new character until it is saved', async () => {
    await type('#creator-first-name', 'Alba');
    expect(JSON.parse(localStorage.getItem(DRAFT_KEY) ?? '{}')).toMatchObject({
      version: 1,
      model: { identity: { firstName: 'Alba' } },
    });
  });

  it('reads a draft from before the choice of the style as anime', () => {
    const { renderStyle, ...before } = emptyModel().visual;
    expect(renderStyle).toBe('anime');
    localStorage.setItem(DRAFT_KEY, JSON.stringify({ version: 1, model: { ...emptyModel(), visual: before } }));
    expect(readDraft()).toEqual(emptyModel());
  });
});
