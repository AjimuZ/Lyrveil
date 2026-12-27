import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { Translator } from '../../core/i18n/translator';
import { AiCardReading } from './ai-card.model';
import { emptyModel } from './card-form';
import { CharacterCard } from './card.model';
import { CharactersStore } from './characters-store';
import { CharacterCreatorScreen, DRAFT_POLL_MS, MAX_DESCRIPTION_LENGTH } from './character-creator-screen';
import { DRAFT_KEY, readDraft } from './draft-storage';
import { LookReading } from './look-reading';
import { NO_PORTRAITS } from './portrait-draft';

@Component({ selector: 'lyr-edit-stub', template: '' })
class EditStub {}

const VOCABULARY = {
  items: [
    { tag: 'red hair', category: 'hair_color', aliases_it: ['capelli rossi', 'rosso'] },
    { tag: 'pink hair', category: 'hair_color', aliases_it: ['capelli rosa'] },
    { tag: 'long hair', category: 'hair_length', aliases_it: ['capelli lunghi'] },
    { tag: 'green eyes', category: 'eye_color', aliases_it: ['occhi verdi'] },
    { tag: 'purple eyes', category: 'eye_color', aliases_it: ['occhi viola'] },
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

/** The character `id` as `GET /characters/{id}` answers it, with `visual` over the draft's empty look. */
function stored(id: string, name: string, versionNo = 1, visual: Partial<CharacterCard['visual']> = {}) {
  return {
    id,
    full_name: name,
    status: 'active',
    is_demo: false,
    current_version_no: versionNo,
    created_at: '2026-12-17T10:00:00Z',
    updated_at: '2026-12-17T10:00:00Z',
    card: {
      ...DRAFT_CARD,
      identity: { ...DRAFT_CARD.identity, first_name: name },
      visual: { ...DRAFT_CARD.visual, ...visual },
    },
  };
}

/** The look of a picture, as `POST /look` answers it. */
const LOOK: LookReading = {
  people: 'one',
  fields: ['hair', 'eyes', 'clothing'],
  visual: {
    hair: 'Capelli rossi, lunghi.',
    eyes: 'Occhi verdi.',
    face: '',
    distinctive_marks: '',
    accessories: '',
    clothing: 'Camicia bianca.',
    identity_en: {
      hair_color: 'red hair',
      hair_length: 'long hair',
      hairstyle: [],
      eye_color: 'green eyes',
      skin: null,
      face: [],
      marks: [],
      accessories: [],
    },
    usual_outfit_en: ['white shirt'],
  },
};
const LOOK_WORDS = 'Capelli rossi, lunghi. Occhi verdi. Camicia bianca.';
const KEPT = `Nella scheda metterò: ${LOOK_WORDS}`;
const FILLED = 'Ho compilato: capelli, occhi, vestiti. Controlla che vada bene.';
const RESTORE = 'Torna alla scheda di prima';

/** The card of another application, with a picture, as `POST /characters/ai-card` answers it. */
const AI_CARD: AiCardReading = {
  name: 'Dario Venturi',
  first_name: 'Dario',
  text: 'Name: Dario Venturi\n\nDescription:\nDario is 34, a night barista.',
  shortened: [],
  warnings: [],
  left_out: { instructions: false, notes: false, greetings: 0 },
  lore_entries: 0,
  picture_state: 'ready',
  picture: { media_type: 'image/png', data_base64: btoa('pixel') },
};

/** How the chat can begin, as a draft from a card answers it. */
const OPENING = {
  title: 'Il turno di notte',
  description: '{{char}} scrive durante la pausa.',
  setting: '',
  opening_message: 'Sei ancora sveglia?',
};

const RED_HAIR = { hair: 'Capelli rossi.', identity_en: { ...DRAFT_CARD.visual.identity_en, hair_color: 'red hair' } };

/** A job as the request that queued it answers. */
function queued(id: string, kind: string, position = 1) {
  return { id, kind, status: 'queued', queue_position: position };
}

/** The result of a job that wrote the card of Dario. */
function written(overrides: object = {}) {
  const proposed_fields = ['identity.first_name', 'identity.age', 'traits'];
  return { card: DRAFT_CARD, proposed_fields, character_id: null, attempts: 1, tags_error: null, ...overrides };
}

/** The job `id` as `GET /jobs/{id}` answers it once it has ended. */
function ended(id: string, kind: string, status: 'completed' | 'failed', result: unknown) {
  return {
    id,
    kind,
    status,
    stage: 'run',
    attempt: 1,
    max_attempts: 2,
    queue_position: 0,
    error_code: status === 'failed' ? 'STRUCTURED_OUTPUT_INVALID' : null,
    error_detail: null,
    result,
  };
}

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
    answerLookModel();
  }

  /** The button that reads the look of a picture asks whether it can whenever it appears. */
  function answerLookModel(): void {
    backend
      .match((r) => r.method === 'GET' && r.url === '/api/v1/look')
      .forEach((request) => request.flush({ state: 'ready' }));
  }

  const lookAsked = (): TestRequest => backend.expectOne((r) => r.method === 'POST' && r.url === '/api/v1/look');

  /** Chooses a picture called `name` in the file dialog of the element `host`. */
  async function choosePicture(host: string, name: string): Promise<void> {
    const chooser = input(`${host} input[type="file"]`);
    const file = new File(['x'], name, { type: 'image/png' });
    Object.defineProperty(chooser, 'files', { configurable: true, value: { length: 1, item: () => file } });
    chooser.dispatchEvent(new Event('change', { bubbles: true }));
    await settle();
  }

  /** Picks a picture to read the look from. Returns the request, still without an answer. */
  async function pickPicture(): Promise<TestRequest> {
    await choosePicture('lyr-look-from-picture', 'disegno.png');
    return lookAsked();
  }

  /** Picks the file of a card at the opening question, whose picture then passes its check. */
  async function pickCard(reading = AI_CARD): Promise<void> {
    await choosePicture('lyr-ai-card-panel', 'dario.png');
    backend.expectOne('/api/v1/characters/ai-card').flush(reading);
    await arrive();
    await arrive();
    lookAsked().flush(LOOK);
    await arrive();
  }

  function choice(label: string): HTMLInputElement {
    const found = [...root.querySelectorAll('label')].find((item) => item.textContent?.trim() === label);
    const box = found?.querySelector('input');
    if (!box) {
      throw new Error(`no choice says ${label}`);
    }
    return box;
  }

  /** Ticks, or unticks, the choice that says `label`. */
  async function tick(label: string): Promise<void> {
    choice(label).click();
    await settle();
  }

  const usePictureOfCard = (): Promise<void> => tick("Usa l'immagine della card come ritratto");

  /** Writes a character from the card at the opening question. The job `id` answers with `result`. */
  async function writeFromCard(id: string, result: object): Promise<void> {
    press('Crea personaggio');
    await settle();
    backend.expectOne('/api/v1/characters/drafts').flush(queued(id, 'character_draft'));
    await arrive();
    await endJob(id, ended(id, 'character_draft', 'completed', result));
  }

  async function readPicture(): Promise<void> {
    (await pickPicture()).flush(LOOK);
    await settle();
  }

  const lookState = (): string => root.querySelector('[data-testid="look-state"]')?.textContent?.trim() ?? '';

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
    press('Realistico');
    await settle();
    backend.expectOne('/api/v1/settings/models').flush({ active: { realistic_image: 'foto' }, image: [] });
    await settle();
  }

  function press(label: string): void {
    button(label).click();
  }

  /** Answers the read of the job `id`, which the screen makes one poll after it learnt of the job. */
  async function endJob(id: string, answer: object): Promise<void> {
    await new Promise((resolve) => setTimeout(resolve, DRAFT_POLL_MS + 50));
    backend.expectOne(`/api/v1/jobs/${id}`).flush(answer);
    await new Promise((resolve) => setTimeout(resolve));
    await settle();
  }

  /** Opens the screen of a new character again, as a reload does. */
  async function openNew(): Promise<void> {
    fixture.destroy();
    fixture = TestBed.createComponent(CharacterCreatorScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    await arrive();
  }

  /** Lets an answer reach the screen. */
  async function arrive(): Promise<void> {
    await new Promise((resolve) => setTimeout(resolve));
    await settle();
  }

  /** Answers the opening question with `text`, whose card the job `id` writes. */
  async function describeWith(text: string, id: string, told = text): Promise<void> {
    await type('#describe-text', text);
    press('Crea personaggio');
    await settle();
    const start = backend.expectOne('/api/v1/characters/drafts');
    expect(start.request.body).toEqual({ description: told });
    start.flush(queued(id, 'character_draft', 2));
    await arrive();
  }

  const portraitAsked = (): TestRequest => backend.expectOne('/api/v1/characters/portraits');
  const removed = (id: string): TestRequest =>
    backend.expectOne((r) => r.method === 'DELETE' && r.url === `/api/v1/characters/portraits/${id}`);

  /** Refuses the portrait that a new card asks for. */
  async function refusePortrait(): Promise<void> {
    const problem = { code: 'CONFLICT', detail: 'Troppe richieste in coda: riprova tra poco.' };
    portraitAsked().flush(problem, { status: 409, statusText: 'Conflict' });
    await arrive();
  }

  /** Queues the portrait the screen has just asked for as `id`, and draws it. */
  async function drawPortrait(id: string): Promise<void> {
    portraitAsked().flush(queued(id, 'image_request'));
    await arrive();
    await endJob(id, ended(id, 'image_request', 'completed', { width: 1024, height: 1024, seed: 7 }));
  }

  /** Opens the edit screen of the character `c1`, which has no avatar. */
  async function openCharacter(character: object): Promise<void> {
    fixture.destroy();
    fixture = TestBed.createComponent(CharacterCreatorScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.componentRef.setInput('id', 'c1');
    fixture.detectChanges();
    (await vi.waitFor(() => backend.expectOne('/api/v1/characters/c1'))).flush(character);
    await settle();
    backend.match((request) => request.url.endsWith('/assets')).forEach((request) => request.flush({ items: [] }));
    await settle();
  }

  /** Saves the form of `c1` and answers with `character` and the translation `t1`. Returns the base version it sent. */
  async function saveCharacter(character: object): Promise<string | null> {
    await save();
    const request = backend.expectOne((r) => r.method === 'PUT' && r.url === '/api/v1/characters/c1');
    const job = { id: 't1', kind: 'visual_profile_translate', status: 'queued', queue_position: 1 };
    request.flush({ ...character, tags_job: job });
    await new Promise((resolve) => setTimeout(resolve));
    await settle();
    return request.request.params.get('base_version');
  }

  async function save(): Promise<void> {
    root.querySelector<HTMLButtonElement>('button[type="submit"]')?.click();
    await settle();
  }

  beforeEach(async () => {
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: vi.fn(() => 'blob:test') });
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn() });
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
    // The tests of the form start from an empty one; those of the opening question call openNew.
    press('Compila a mano');
    await settle();
  });

  afterEach(() => {
    localStorage.removeItem(DRAFT_KEY);
    answerLookModel();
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
    expect(request.request.params.has('draft_job_id')).toBe(false);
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

  it('says how a colour that nobody is born with looks in a photo, and only for a realistic character', async () => {
    const dyed = 'In una foto questo colore sembra una tinta.';
    const lenses = 'In una foto questo colore sembra dato da lenti a contatto.';
    await type('#creator-hair-color', 'pink hair');
    await type('#creator-eye-color', 'purple eyes');
    expect(root.textContent).not.toContain('In una foto questo colore');

    await chooseRealistic();
    expect(root.querySelector('#creator-hair-color-hint')?.textContent).toBe(dyed);
    expect(root.querySelector('#creator-eye-color-hint')?.textContent).toBe(lenses);
    expect(input('#creator-hair-color').getAttribute('aria-describedby')).toBe('creator-hair-color-hint');

    await type('#creator-hair-color', 'red hair');
    expect(root.textContent).not.toContain(dyed);
    expect(input('#creator-hair-color').getAttribute('aria-describedby')).toBeNull();
    expect(root.textContent).toContain(lenses);
    await type('#creator-eye-color', 'green eyes');
    expect(root.textContent).not.toContain(lenses);
  });

  it('says what each choice of the seed does, and asks for the starting value only where it is used', async () => {
    const hint = () => root.querySelector('#creator-seed-policy-hint')?.textContent;
    expect(hint()).toBe('Ogni foto parte da un numero diverso.');
    expect(root.querySelector('#creator-base-seed')).toBeNull();

    await type('#creator-seed-policy', 'base_offset');
    expect(hint()).toBe('La prima foto parte dal valore iniziale e ogni foto dopo aggiunge uno.');
    await type('#creator-base-seed', '7');
    expect(root.querySelector('#creator-base-seed-error')).toBeNull();

    await type('#creator-seed-policy', 'random');
    expect(root.querySelector('#creator-base-seed')).toBeNull();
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
    press('Fill it in by hand');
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

  it('opens on one question, and shows the card as soon as it is written', async () => {
    await openNew();
    expect(root.querySelector('#creator-first-name')).toBeNull();
    expect(button('Crea personaggio').disabled).toBe(true);
    press('Una fotografa sempre in viaggio');
    await settle();
    expect(input('#describe-text').value).toContain('Una fotografa di 31 anni');
    await chooseRealistic();

    await describeWith('Un barista di 34 anni, calmo.', 'j1');
    // The examples would replace what the user wrote.
    expect(root.textContent).not.toContain('Una fotografa sempre in viaggio');
    expect(root.textContent).toContain('Scrivo la scheda…');
    expect(root.textContent).toContain('In coda: posizione 2.');
    await endJob('j1', ended('j1', 'character_draft', 'completed', written()));
    // The choice of the style in **Aspetto** reads the models too.
    backend.expectOne('/api/v1/settings/models').flush({ active: { realistic_image: 'foto' }, image: [] });
    await settle();

    expect(input('#creator-first-name').value).toBe('Dario');
    expect(input('#creator-age').value).toBe('34');
    expect(root.textContent).toContain('Campi scritti dal modello: Nome, Età, Personalità.');
    // Each field the model filled is marked beside its label; the others are not.
    expect(input('#creator-first-name').closest('lyr-field')?.textContent).toContain('proposto');
    expect(input('#creator-occupation').closest('lyr-field')?.textContent).not.toContain('proposto');
    // The card answers with the default style; the one the user chose stays, and the portrait is drawn in it.
    expect(button('Realistico').getAttribute('aria-pressed')).toBe('true');
    expect(root.textContent).toContain('Modifiche non salvate');
    expect(root.textContent).not.toContain('Mancano i tag inglesi');
    const portrait = portraitAsked();
    expect(portrait.request.body).toMatchObject({
      card: { identity: { first_name: 'Dario' }, visual: { render_style: 'realistic' } },
      draft_job_id: 'j1',
    });
    portrait.flush(queued('p1', 'image_request', 3));
    await arrive();
    expect(root.textContent).toContain('Dario, 34 anni');
    expect(root.textContent).toContain('Disegno il ritratto. In coda: posizione 3.');
    backend.expectNone((r) => r.url === '/api/v1/characters');
  });

  it('draws another portrait, goes back to the first and saves the character with it', async () => {
    await openNew();
    await describeWith('Un barista di 34 anni, calmo.', 'j1');
    await endJob('j1', ended('j1', 'character_draft', 'completed', written()));
    await drawPortrait('p1');
    const shown = (): string | null | undefined => root.querySelector('[data-testid="portrait"]')?.getAttribute('src');
    expect(shown()).toBe('/media/portraits/p1/original');

    press('Un altro ritratto');
    await settle();
    await drawPortrait('p2');
    expect(shown()).toBe('/media/portraits/p2/original');
    root.querySelector<HTMLButtonElement>('button[aria-label="Ritratto 1"]')?.click();
    await settle();
    expect(shown()).toBe('/media/portraits/p1/original');
    expect(root.textContent).not.toContain('questo ritratto mostra quello di prima');
    await type('#creator-hair', 'Capelli neri.');
    expect(root.textContent).toContain('questo ritratto mostra quello di prima');

    await save();
    const created = backend.expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters');
    expect(created.request.params.get('portrait_job_id')).toBe('p1');
    // The newest portrait holds the tags of the look, whichever of them the user kept.
    expect(created.request.params.get('draft_job_id')).toBe('p2');
    created.flush({ id: 'c1', avatar_url: '/media/assets/a1/thumbnail', tags_job: null });
    await arrive();
    removed('p2').flush(null);
    expect(localStorage.getItem(DRAFT_KEY)).toBeNull();
  });

  it('keeps the card when its portrait cannot be drawn, says why and saves without it', async () => {
    await openNew();
    await describeWith('Un barista di 34 anni, calmo.', 'j1');
    await endJob('j1', ended('j1', 'character_draft', 'completed', written()));
    portraitAsked().flush(queued('p1', 'image_request'));
    await arrive();
    const reason = 'Il modello per le immagini non è installato.';
    await endJob('p1', { ...ended('p1', 'image_request', 'failed', null), error_detail: reason });

    expect(root.querySelector('lyr-portrait-panel [role="alert"]')?.textContent).toContain(reason);
    expect(input('#creator-first-name').value).toBe('Dario');
    expect(button('Disegna il ritratto').disabled).toBe(false);
    await save();
    const created = backend.expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters');
    expect(created.request.params.has('portrait_job_id')).toBe(false);
    created.flush({ id: 'c1', avatar_url: null, tags_job: null });
    await arrive();
  });

  it('says which pictures may be uploaded, beside the button that takes one (T-CHR-22)', () => {
    const upload = button("Carica un'immagine come ritratto");
    const notice = root.querySelector(`#${upload.getAttribute('aria-describedby')}`);
    expect(notice?.textContent).toContain('Carica solo immagini che hai il diritto di usare.');
    expect(notice?.textContent).toContain('Non usare foto di persone reali senza il loro consenso.');
  });

  it('draws the portrait of a card written by hand once it has a name, an adult age and a valid look', async () => {
    expect(button('Disegna il ritratto').disabled).toBe(true);
    await type('#creator-first-name', 'Alba');
    await type('#creator-age', '17');
    expect(button('Disegna il ritratto').disabled).toBe(true);
    expect(root.textContent).toContain("un'età da 18 anni in su");
    await type('#creator-age', '27');
    press('Disegna il ritratto');
    await settle();
    const portrait = portraitAsked();
    expect(portrait.request.body).toMatchObject({ card: { identity: { age: 27 } }, draft_job_id: null });
    portrait.flush(queued('p1', 'image_request'));
    await arrive();

    press('Annulla il ritratto');
    await settle();
    removed('p1').flush(null);
    expect(button('Disegna il ritratto').disabled).toBe(false);
  });

  it('goes on after a reload with the card that was being written', async () => {
    await openNew();
    await describeWith('Un barista di 34 anni, calmo.', 'j1');
    // Leaving asks nothing: the browser keeps the description and the job.
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(false);

    await openNew();
    expect(input('#describe-text').value).toBe('Un barista di 34 anni, calmo.');
    backend.expectOne('/api/v1/jobs/j1').flush(ended('j1', 'character_draft', 'completed', written()));
    await arrive();
    expect(input('#creator-first-name').value).toBe('Dario');
    await refusePortrait();
    expect(root.textContent).toContain('Troppe richieste in coda');
  });

  it('goes on after a reload with its portraits, without those the server no longer has', async () => {
    await openNew();
    await describeWith('Un barista di 34 anni, calmo.', 'j1');
    await endJob('j1', ended('j1', 'character_draft', 'completed', written()));
    await drawPortrait('p1');
    press('Un altro ritratto');
    await settle();
    await drawPortrait('p2');
    press('Un altro ritratto');
    await settle();
    portraitAsked().flush(queued('p3', 'image_request'));
    await arrive();

    await openNew();
    backend.expectOne('/api/v1/jobs/p1').flush(ended('p1', 'image_request', 'completed', {}));
    const gone = { code: 'NOT_FOUND', detail: 'Operazione non trovata.' };
    backend.expectOne('/api/v1/jobs/p2').flush(gone, { status: 404, statusText: 'Not Found' });
    await arrive();
    expect(root.textContent).toContain("l'ho ripreso da dove l'avevi lasciato");
    expect(root.querySelector('[data-testid="portrait"]')?.getAttribute('src')).toBe('/media/portraits/p1/original');
    expect(root.querySelector('lyr-portrait-panel [role="alert"]')).toBeNull();

    // The one that was being drawn is followed again.
    backend.expectOne('/api/v1/jobs/p3').flush(ended('p3', 'image_request', 'completed', {}));
    await arrive();
    expect(root.querySelector('[data-testid="portrait"]')?.getAttribute('src')).toBe('/media/portraits/p3/original');

    press('Scarta la bozza');
    await settle();
    removed('p1').flush(null);
    removed('p3').flush(null);
    expect(input('#describe-text').value).toBe('');
    expect(localStorage.getItem(DRAFT_KEY)).toBeNull();
  });

  it('stops the card that is being written, and keeps the description', async () => {
    await openNew();
    await describeWith('Un barista di 34 anni, calmo.', 'j1');
    press('Annulla');
    await settle();
    backend.expectOne('/api/v1/jobs/j1/cancel').flush({ id: 'j1', status: 'cancelled' });
    expect(input('#describe-text').value).toBe('Un barista di 34 anni, calmo.');
    expect(button('Crea personaggio').disabled).toBe(false);
  });

  it('says that a draft came without its tags, and adds them alone when the user asks again', async () => {
    await openNew();
    await describeWith('Un barista dai capelli rossi.', 'j3');
    const untagged = { ...DRAFT_CARD, visual: { ...DRAFT_CARD.visual, hair: RED_HAIR.hair } };
    const proposed_fields = ['identity.first_name', 'visual.hair'];
    const first = written({ card: untagged, proposed_fields, tags_error: 'STRUCTURED_OUTPUT_INVALID' });
    await endJob('j3', ended('j3', 'character_draft', 'completed', first));
    await refusePortrait();
    expect(root.textContent).toContain("Mancano i tag inglesi dell'aspetto");

    await type('#creator-occupation', 'Barman');
    press('Riprova i tag');
    await settle();
    const retry = backend.expectOne('/api/v1/characters/drafts/tags');
    expect(retry.request.body).toMatchObject({
      card: { identity: { occupation: 'Barman' }, visual: { hair: 'Capelli rossi.' } },
      draft_job_id: 'j3',
    });
    retry.flush(queued('j4', 'character_draft'));
    const tagged = { ...DRAFT_CARD, visual: { ...DRAFT_CARD.visual, ...RED_HAIR } };
    const second = written({ card: tagged, proposed_fields: ['visual.identity_en.hair_color'], attempts: 0 });
    await endJob('j4', ended('j4', 'character_draft', 'completed', second));

    expect(input('#creator-hair-color').value).toBe('red hair');
    expect(input('#creator-occupation').value).toBe('Barman');
    expect(root.textContent).toContain('Campi scritti dal modello: Nome, Capelli, Colore dei capelli.');
    expect(root.textContent).not.toContain('Mancano i tag inglesi');

    // The create names the job that wrote the tags, so a text rewritten after it gets new ones.
    await type('#creator-hair', 'Capelli neri.');
    expect(JSON.parse(localStorage.getItem(DRAFT_KEY) ?? '{}')).toMatchObject({ draftJobId: 'j4' });
    await save();
    const created = backend.expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters');
    expect(created.request.params.get('draft_job_id')).toBe('j4');
    created.flush({ id: 'c1', tags_job: null });
    await settle();
  });

  it('changes the card on show, names what changed and puts the previous card back', async () => {
    expect(root.textContent).not.toContain('Cambia questa scheda');
    await type('#creator-first-name', 'Dario');
    await type('#creator-age', '34');
    await type('#creator-occupation', 'Barista');
    await type('#creator-assist', 'Fallo più ironico.');
    press('Cambia questa scheda');
    await settle();
    const start = backend.expectOne('/api/v1/characters/drafts');
    expect(start.request.body).toMatchObject({
      description: 'Fallo più ironico.',
      card: { identity: { first_name: 'Dario', age: 34, occupation: 'Barista' } },
      draft_job_id: null,
    });
    start.flush({ id: 'j5', kind: 'character_draft', status: 'queued', queue_position: 1 });
    const card = { ...DRAFT_CARD, identity: { ...DRAFT_CARD.identity, occupation: 'Comico' } };
    const result = { character_id: null, attempts: 1, tags_error: null, card };
    const proposed_fields = ['identity.occupation', 'traits'];
    await endJob('j5', ended('j5', 'character_draft', 'completed', { ...result, proposed_fields }));

    expect(input('#creator-occupation').value).toBe('Comico');
    expect(root.textContent).toContain('Campi cambiati dal modello: Occupazione, Personalità.');

    press('Torna alla scheda di prima');
    await settle();
    expect(input('#creator-occupation').value).toBe('Barista');
    expect(root.textContent).not.toContain('Campi cambiati dal modello');
    expect(root.textContent).not.toContain('Torna alla scheda di prima');
    backend.expectNone((r) => r.url === '/api/v1/characters');
  });

  it('starts a change from the stored card, and from the form once it holds another unsaved change', async () => {
    await openCharacter(stored('c1', 'Dario'));
    expect(root.textContent).not.toContain('Parti da una descrizione');
    expect(root.querySelector('lyr-portrait-panel')).toBeNull();
    await type('#creator-assist', 'Fallo più ironico.');
    press('Cambia questa scheda');
    await settle();
    const first = backend.expectOne('/api/v1/characters/drafts');
    expect(first.request.body).toEqual({ description: 'Fallo più ironico.', character_id: 'c1' });
    first.flush(queued('j6', 'character_draft'));
    const card = { ...DRAFT_CARD, identity: { ...DRAFT_CARD.identity, occupation: 'Comico' } };
    const result = { character_id: 'c1', attempts: 1, tags_error: null, card };
    await endJob('j6', ended('j6', 'character_draft', 'completed', { ...result, proposed_fields: ['identity.occupation'] }));

    press('Cambia questa scheda');
    await settle();
    const second = backend.expectOne('/api/v1/characters/drafts');
    expect(second.request.body).toMatchObject({ card: { identity: { occupation: 'Comico' } }, draft_job_id: 'j6' });
    expect(second.request.body).not.toHaveProperty('character_id');
    second.flush(queued('j7', 'character_draft'));
    await endJob('j7', ended('j7', 'character_draft', 'completed', { ...result, proposed_fields: [] }));

    expect(root.textContent).toContain('Il modello non ha cambiato nulla.');
    expect(input('#creator-occupation').value).toBe('Comico');

    // The save names the draft whose card the form holds, and the version the draft started from.
    await save();
    const saved = backend.expectOne((r) => r.method === 'PUT' && r.url === '/api/v1/characters/c1');
    expect(saved.request.params.get('draft_job_id')).toBe('j6');
    expect(saved.request.params.get('base_version')).toBe('1');
    saved.flush({ ...stored('c1', 'Dario', 2), tags_job: null });
    await new Promise((resolve) => setTimeout(resolve));
    await settle();
    await type('#creator-occupation', 'Barman');
    await save();
    const next = backend.expectOne((r) => r.method === 'PUT' && r.url === '/api/v1/characters/c1');
    expect(next.request.params.has('draft_job_id')).toBe(false);
    next.flush({ ...stored('c1', 'Dario', 3), tags_job: null });
    await new Promise((resolve) => setTimeout(resolve));
    await settle();
  });

  it('leaves a draft that was asked for the character of the address before', async () => {
    await openCharacter(stored('c1', 'Dario'));
    await type('#creator-assist', 'Fallo più ironico.');
    press('Cambia questa scheda');
    await settle();
    backend
      .expectOne('/api/v1/characters/drafts')
      .flush({ id: 'j8', kind: 'character_draft', status: 'queued', queue_position: 1 });
    await new Promise((resolve) => setTimeout(resolve, DRAFT_POLL_MS + 50));
    const read = backend.expectOne('/api/v1/jobs/j8');

    fixture.componentRef.setInput('id', 'c2');
    await settle();
    (await vi.waitFor(() => backend.expectOne('/api/v1/characters/c2'))).flush(stored('c2', 'Nerea'));
    await settle();
    const result = { character_id: 'c1', attempts: 1, tags_error: null, card: DRAFT_CARD, proposed_fields: ['traits'] };
    read.flush(ended('j8', 'character_draft', 'completed', result));
    await new Promise((resolve) => setTimeout(resolve));
    await settle();

    expect(input('#creator-first-name').value).toBe('Nerea');
    expect(root.textContent).not.toContain('Campi cambiati dal modello');
    backend.match((request) => request.url.endsWith('/assets')).forEach((request) => request.flush({ items: [] }));
  });

  it('follows the tags a save queued and shows them in the form as the saved state', async () => {
    await openCharacter(stored('c1', 'Dario'));
    await type('#creator-hair', 'Capelli rossi.');
    expect(await saveCharacter(stored('c1', 'Dario', 2, { hair: 'Capelli rossi.' }))).toBe('1');
    expect(root.textContent).toContain('Il modello ricava dall');

    await endJob('t1', ended('t1', 'visual_profile_translate', 'completed', { version_no: 3 }));
    (await vi.waitFor(() => backend.expectOne('/api/v1/characters/c1'))).flush(stored('c1', 'Dario', 3, RED_HAIR));
    await new Promise((resolve) => setTimeout(resolve));
    await settle();

    expect(input('#creator-hair-color').value).toBe('red hair');
    expect(root.textContent).toContain("Tag inglesi dell'aspetto aggiunti: versione 3. Li trovi in Aspetto");
    expect(root.textContent).not.toContain('Modifiche non salvate');
  });

  it('leaves unsaved changes alone when the tags arrive, and saves them over the version they started from', async () => {
    await openCharacter(stored('c1', 'Dario'));
    await type('#creator-hair', 'Capelli rossi.');
    await saveCharacter(stored('c1', 'Dario', 2, { hair: 'Capelli rossi.' }));
    await type('#creator-occupation', 'Barman');

    await endJob('t1', ended('t1', 'visual_profile_translate', 'completed', { version_no: 3 }));
    (await vi.waitFor(() => backend.expectOne('/api/v1/characters/c1'))).flush(stored('c1', 'Dario', 3, RED_HAIR));
    await new Promise((resolve) => setTimeout(resolve));
    await settle();

    expect(input('#creator-occupation').value).toBe('Barman');
    expect(root.textContent).toContain('versione 3. Li vedrai nel modulo quando salvi');
    await save();
    const request = backend.expectOne((r) => r.method === 'PUT' && r.url === '/api/v1/characters/c1');
    expect(request.request.params.get('base_version')).toBe('2');
    request.flush({ ...stored('c1', 'Dario', 4, RED_HAIR), tags_job: null });
    await new Promise((resolve) => setTimeout(resolve));
    await settle();
    expect(input('#creator-hair-color').value).toBe('red hair');
    expect(root.textContent).not.toContain('Li vedrai nel modulo');
  });

  it('says that the model could not write the tags of a saved look', async () => {
    await openCharacter(stored('c1', 'Dario'));
    await type('#creator-hair', 'Capelli rossi.');
    await saveCharacter(stored('c1', 'Dario', 2, { hair: 'Capelli rossi.' }));

    await endJob('t1', ended('t1', 'visual_profile_translate', 'failed', null));

    expect(root.textContent).toContain('Il modello non è riuscito a ricavare i tag inglesi');
    expect(input('#creator-hair').value).toBe('Capelli rossi.');
  });

  it('says why a card was not written, and keeps the description', async () => {
    await openNew();
    await describeWith('Un personaggio.', 'j2');
    const reason = "L'età deve essere almeno 18.";
    await endJob('j2', { ...ended('j2', 'character_draft', 'failed', null), error_detail: reason });

    expect(root.querySelector('[role="alert"]')?.textContent).toContain(reason);
    expect(input('#describe-text').value).toBe('Un personaggio.');
    press('Compila a mano');
    await settle();
    expect(input('#creator-first-name').value).toBe('');
    expect(root.querySelector('[role="alert"]')).toBeNull();
  });

  it('says that the character was saved without the picture chosen for it', async () => {
    TestBed.inject(CharactersStore).rememberMissingPicture('c1');
    await openCharacter(stored('c1', 'Dario'));
    expect(root.textContent).toContain('la sua immagine non è stata aggiunta');
    await openCharacter(stored('c1', 'Dario'));
    expect(root.textContent).not.toContain('la sua immagine non è stata aggiunta');
  });

  it('suggests a new avatar after a save that changed the style, and only after that one', async () => {
    await openCharacter(stored('c1', 'Dario'));
    await chooseRealistic();
    expect(root.textContent).toContain('Modifiche non salvate');
    expect(root.textContent).not.toContain('Hai cambiato lo stile');

    const answer = async (versionNo: number): Promise<void> => {
      await save();
      const request = backend.expectOne((r) => r.method === 'PUT' && r.url === '/api/v1/characters/c1');
      expect(request.request.body).toMatchObject({ visual: { render_style: 'realistic' } });
      request.flush({ ...stored('c1', 'Dario', versionNo, { render_style: 'realistic' }), tags_job: null });
      await new Promise((resolve) => setTimeout(resolve));
      await settle();
    };
    await answer(2);
    expect(root.textContent).toContain('Hai cambiato lo stile: le immagini già fatte restano come sono.');

    root.querySelector<HTMLButtonElement>('.tab:nth-child(1)')?.click();
    await settle();
    press("Vai all'avatar");
    await settle();
    expect(root.querySelector('#creator-panel-appearance')?.hasAttribute('hidden')).toBe(false);

    await answer(2);
    expect(root.textContent).toContain('Nessuna modifica da salvare.');
    expect(root.textContent).not.toContain('Hai cambiato lo stile');
  });

  it('shows the character of a new address in place of the one on show, as after an import from its header', async () => {
    await openCharacter(stored('c1', 'Dario'));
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

  it('keeps the look of a picture for the next card, and puts it there before the portrait (T-CHR-25)', async () => {
    await openNew();
    const read = await pickPicture();
    expect(lookState()).toBe("Guardo l'immagine…");
    expect(button('Compila a mano').disabled).toBe(true);
    read.flush(LOOK);
    await settle();
    expect(lookState()).toBe(KEPT);
    expect(button('Compila a mano').disabled).toBe(false);
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(false);

    // A reload keeps the words. The model is told them after the description, which leaves them their room.
    await openNew();
    expect(lookState()).toBe(KEPT);
    const told = `\n\nIl suo aspetto: ${LOOK_WORDS}`;
    expect(input('#describe-text').getAttribute('maxlength')).toBe(String(MAX_DESCRIPTION_LENGTH - told.length));
    const words = 'Un barista di 34 anni, calmo.';
    await describeWith(words, 'j1', words + told);
    expect(readDraft()?.description).toBe(words);
    const tags = { hair_color: 'pink hair', eye_color: 'green eyes', extra: ['pointy ears'] };
    const identity_en = { ...DRAFT_CARD.visual.identity_en, ...tags };
    const own = { face: 'Viso ovale, orecchie a punta.', hair: 'Capelli rosa.', eyes: 'Occhi verdi, attenti.' };
    const visual = { ...DRAFT_CARD.visual, ...own, identity_en };
    const ofHair = ['visual.hair', 'visual.identity_en.hair_color'];
    const proposed_fields = ['identity.first_name', 'visual.face', 'visual.eyes', ...ofHair];
    const result = written({ card: { ...DRAFT_CARD, visual }, proposed_fields });
    await endJob('j1', ended('j1', 'character_draft', 'completed', result));

    const portrait = portraitAsked();
    expect(portrait.request.body).toMatchObject({
      card: {
        visual: {
          face: 'Viso ovale, orecchie a punta.',
          hair: 'Capelli rossi, lunghi.',
          // The model wrote the eyes of the picture in its own words.
          eyes: 'Occhi verdi, attenti.',
          clothing: 'Camicia bianca.',
          identity_en: { hair_color: 'red hair', eye_color: 'green eyes', extra: ['pointy ears'] },
          usual_outfit_en: ['white shirt'],
        },
      },
      draft_job_id: 'j1',
    });
    portrait.flush({ code: 'CONFLICT', detail: 'Troppe richieste.' }, { status: 409, statusText: 'Conflict' });
    await arrive();
    expect(input('#creator-hair').value).toBe('Capelli rossi, lunghi.');
    expect(root.textContent).toContain('Campi scritti dal modello: Nome, Viso, Occhi.');
    expect(lookState()).toBe(
      'Ho compilato: capelli, vestiti. Controlla che vada bene. ' +
        'Restano i tag liberi: pointy ears. Controlla che vadano ancora bene.',
    );

    // A change to the card on show is about the words of the user: the picture does not come back.
    await type('#creator-assist', 'Falla bionda.');
    press('Cambia questa scheda');
    await settle();
    backend.expectOne('/api/v1/characters/drafts').flush(queued('j2', 'character_draft'));
    const blond = { ...DRAFT_CARD, visual: { ...visual, hair: 'Capelli biondi.' } };
    const changed = written({ card: blond, proposed_fields: ['visual.hair'] });
    await endJob('j2', ended('j2', 'character_draft', 'completed', changed));
    expect(input('#creator-hair').value).toBe('Capelli biondi.');
    expect(lookState()).toBe('');
  });

  it('says why the server refuses a description that is too long with the words of the look (T-CHR-25)', async () => {
    await openNew();
    await type('#describe-text', 'a'.repeat(MAX_DESCRIPTION_LENGTH));
    await readPicture();
    press('Crea personaggio');
    await settle();
    const start = backend.expectOne('/api/v1/characters/drafts');
    const { description } = start.request.body as { description: string };
    expect(description.length).toBeGreaterThan(MAX_DESCRIPTION_LENGTH);
    const detail = 'La descrizione può avere al massimo 2000 caratteri.';
    start.flush({ code: 'VALIDATION_ERROR', detail }, { status: 422, statusText: 'Unprocessable Content' });
    await settle();
    expect(root.querySelector('lyr-describe-character [role="alert"]')?.textContent).toBe(detail);
    expect(input('#describe-text').value).toHaveLength(MAX_DESCRIPTION_LENGTH);
    expect(lookState()).toBe(KEPT);
  });

  it('takes the kept look off, or starts from it a card that is written by hand (T-CHR-25)', async () => {
    await openNew();
    await readPicture();
    press('Togli');
    await settle();
    expect(lookState()).toBe('');
    expect(document.activeElement).toBe(button("Ricava l'aspetto da un'immagine"));
    expect(localStorage.getItem(DRAFT_KEY)).toBeNull();

    await readPicture();
    press('Compila a mano');
    await settle();
    expect(input('#creator-first-name').value).toBe('');
    expect(input('#creator-hair').value).toBe('Capelli rossi, lunghi.');
    expect(input('#creator-hair-color').value).toBe('red hair');
    expect(lookState()).toBe(FILLED);

    await type('#creator-first-name', 'Alba');
    await type('#creator-age', '27');
    await save();
    const create = backend.expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters');
    expect(create.request.body).toMatchObject({
      visual: {
        hair: 'Capelli rossi, lunghi.',
        identity_en: { hair_color: 'red hair', hair_length: 'long hair' },
        usual_outfit_en: ['white shirt'],
      },
    });
    create.flush({ id: 'c1' });
    await settle();
    expect(localStorage.getItem(DRAFT_KEY)).toBeNull();
  });

  it('keeps a look for the next card when one is written already, and says so (T-CHR-25)', async () => {
    await type('#creator-first-name', 'Alba');
    press('Parti da una descrizione');
    await settle();
    await readPicture();
    expect(lookState()).toBe(`Nella prossima scheda metterò: ${LOOK_WORDS}`);
    press('Torna alla scheda');
    await settle();
    expect(input('#creator-first-name').value).toBe('Alba');
    expect(input('#creator-hair').value).toBe('');
    expect(lookState()).toBe('');
  });

  it('fills the look of a stored character from a picture, without what is locked (T-CHR-25)', async () => {
    const before = { hair: 'Capelli neri.', eyes: 'Occhi neri.', body: 'Alta.' };
    await openCharacter(stored('c1', 'Alba', 1, { ...before, locked_fields: ['eyes'] }));
    await type('#creator-assist', 'Falla ridere di più.');
    const read = await pickPicture();
    // The answer goes into the form, so nothing else may replace or store the form meanwhile.
    expect(button('Cambia questa scheda').disabled).toBe(true);
    expect(button('Salva personaggio').disabled).toBe(true);
    read.flush(LOOK);
    await settle();
    expect(button('Cambia questa scheda').disabled).toBe(false);
    expect(button('Salva personaggio').disabled).toBe(false);
    expect(lookState()).toBe(
      'Ho compilato: capelli, vestiti. Controlla che vada bene. Bloccati, quindi lasciati come sono: occhi.',
    );
    expect(input('#creator-hair').value).toBe('Capelli rossi, lunghi.');
    expect(input('#creator-eyes').value).toBe('Occhi neri.');

    press(RESTORE);
    await settle();
    expect(input('#creator-hair').value).toBe('Capelli neri.');
    expect(lookState()).toBe('');
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(false);

    await readPicture();
    await save();
    const update = backend.expectOne((r) => r.method === 'PUT' && r.url === '/api/v1/characters/c1');
    // The tags go with their text, so the server has nothing to translate.
    expect(update.request.body).toMatchObject({
      visual: {
        hair: 'Capelli rossi, lunghi.',
        eyes: 'Occhi neri.',
        body: 'Alta.',
        clothing: 'Camicia bianca.',
        identity_en: { hair_color: 'red hair', eye_color: null },
        usual_outfit_en: ['white shirt'],
      },
    });
    const { visual } = update.request.body as CharacterCard;
    update.flush({ ...stored('c1', 'Alba', 2, visual), tags_job: null });
    await arrive();
    expect(root.textContent).toContain('Modifiche salvate. Versione 2.');
    expect(lookState()).toBe('');
    expect(root.textContent).not.toContain(RESTORE);
  });

  it('names the free tags that stay, and says when the card is that of the picture already (T-CHR-25)', async () => {
    const extra = ['blue hair streak', 'moon earring'];
    const identity_en = { ...DRAFT_CARD.visual.identity_en, extra };
    await openCharacter(stored('c1', 'Alba', 1, { hair: 'Capelli neri, con una ciocca blu.', identity_en }));
    await readPicture();
    const stay = 'Restano i tag liberi: blue hair streak, moon earring. Controlla che vadano ancora bene.';
    expect(lookState()).toBe(`${FILLED} ${stay}`);

    // A text that the user rewrote is not the picture's, whatever its tags.
    await type('#creator-hair', 'Capelli biondi, cortissimi.');
    await readPicture();
    expect(lookState()).toBe(`Ho compilato: capelli. Controlla che vada bene. ${stay}`);
    expect(input('#creator-hair').value).toBe('Capelli rossi, lunghi.');
    press(RESTORE);
    await settle();
    expect(input('#creator-hair').value).toBe('Capelli biondi, cortissimi.');

    await readPicture();
    await save();
    const update = backend.expectOne((r) => r.method === 'PUT' && r.url === '/api/v1/characters/c1');
    const { visual } = update.request.body as CharacterCard;
    update.flush({ ...stored('c1', 'Alba', 2, visual), tags_job: null });
    await arrive();
    await readPicture();
    expect(lookState()).toBe("L'aspetto della scheda è già quello dell'immagine.");
    expect(root.textContent).not.toContain(RESTORE);
  });

  it('puts back the portrait that was being drawn while a picture was read (T-CHR-25)', async () => {
    const shown = (): string | null | undefined => root.querySelector('[data-testid="portrait"]')?.getAttribute('src');
    await type('#creator-first-name', 'Alba');
    await type('#creator-age', '27');
    press('Disegna il ritratto');
    await settle();
    portraitAsked().flush(queued('p1', 'image_request'));
    await arrive();
    await readPicture();
    await endJob('p1', ended('p1', 'image_request', 'completed', { width: 1024, height: 1024, seed: 7 }));
    expect(root.textContent).toContain('questo ritratto mostra quello di prima');

    press(RESTORE);
    await settle();
    expect(input('#creator-hair').value).toBe('');
    expect(shown()).toBe('/media/portraits/p1/original');
    expect(root.textContent).not.toContain('questo ritratto mostra quello di prima');
    await save();
    const created = backend.expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters');
    expect(created.request.params.get('portrait_job_id')).toBe('p1');
    // The job of that portrait holds the tags of this look, so the server does not write them again.
    expect(created.request.params.get('draft_job_id')).toBe('p1');
    created.flush({ id: 'c1', avatar_url: '/media/assets/a1/thumbnail', tags_job: null });
    await arrive();
  });

  it('says that the portrait shows the look from before the picture (T-CHR-25)', async () => {
    await type('#creator-first-name', 'Alba');
    await type('#creator-age', '27');
    press('Disegna il ritratto');
    await settle();
    await drawPortrait('p1');
    expect(root.textContent).not.toContain('questo ritratto mostra quello di prima');
    await readPicture();
    expect(root.textContent).toContain('questo ritratto mostra quello di prima');
  });

  it('writes a character from the card of another application, with nothing to describe (T-CHR-30)', async () => {
    await openNew();
    await pickCard();
    expect(root.querySelector('label[for="describe-text"]')?.textContent).toBe('Vuoi qualcosa di diverso dalla card?');
    expect(root.textContent).not.toContain('Una fotografa sempre in viaggio');
    press('Crea personaggio');
    await settle();
    const start = backend.expectOne('/api/v1/characters/drafts');
    expect(start.request.body).toEqual({ description: '', ai_card_text: AI_CARD.text, language: 'it' });
    start.flush(queued('j1', 'character_draft'));
    await arrive();
    expect(input('lyr-ai-card-panel textarea').disabled).toBe(true);
    await endJob('j1', ended('j1', 'character_draft', 'completed', written({ opening: null, card_shortened: true })));

    // The picture was not chosen, so the portrait is drawn as always.
    await refusePortrait();
    expect(input('#creator-first-name').value).toBe('Dario');
    expect(root.textContent).toContain('il modello ne ha letto solo la prima parte');

    // The next character comes from a description alone, once the card is off.
    press('Parti da una descrizione');
    await settle();
    press('Togli la card');
    await settle();
    await describeWith('Un cuoco di 45 anni.', 'j2');
    await endJob('j2', ended('j2', 'character_draft', 'completed', written()));
    await refusePortrait();
    expect(root.textContent).not.toContain('il modello ne ha letto solo la prima parte');
  });

  it('makes the picture of the card the portrait when the user chose it (T-CHR-30)', async () => {
    await openNew();
    await pickCard();
    await usePictureOfCard();
    await type('#describe-text', 'Un carattere più dolce.');
    await writeFromCard('j1', written({ opening: null, card_shortened: false }));

    backend.expectNone('/api/v1/characters/portraits');
    expect(root.querySelector('[data-testid="portrait"]')?.getAttribute('src')).toBe('blob:test');
    expect(root.querySelector('lyr-ai-card-outcome')?.textContent?.trim()).toBe('');
    await save();
    const created = backend.expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters');
    expect(created.request.params.has('portrait_job_id')).toBe(false);
    created.flush({ id: 'c1', avatar_url: null, tags_job: null });
    await arrive();
    const upload = backend.expectOne('/api/v1/characters/c1/assets');
    expect(((upload.request.body as FormData).get('file') as File).size).toBe('pixel'.length);
    // A page that is left during the upload does not bring back a character that is saved.
    expect(localStorage.getItem(DRAFT_KEY)).toBeNull();
    upload.flush({ id: 'a1' });
    await arrive();
  });

  it('takes neither picture nor lore for a character with another name, and says why (T-CHR-30)', async () => {
    await openNew();
    await pickCard({ ...AI_CARD, lore_entries: 3 });
    await usePictureOfCard();
    const card = { ...DRAFT_CARD, identity: { ...DRAFT_CARD.identity, first_name: 'Sandro' } };
    await writeFromCard('j1', written({ card, opening: OPENING, card_shortened: false }));
    expect(portraitAsked().request.body).toMatchObject({ card: { identity: { first_name: 'Sandro' } } });
    const outcome = root.querySelector('lyr-ai-card-outcome')?.textContent;
    expect(outcome).toContain('Il personaggio non ha lo stesso nome della card (Dario Venturi).');
    expect(outcome).toContain("L'immagine della card mostrerebbe qualcun altro");
    expect(outcome).toContain('Le voci di lore della card parlano di qualcun altro');
    expect(outcome).not.toContain('Aggiungi anche');
    // The scenario was written for this character.
    expect(outcome).toContain('Salva anche lo scenario «Il turno di notte»');
  });

  it('saves the scenario and the lore after the character, and its page says so (T-CHR-30)', async () => {
    await openNew();
    await pickCard({ ...AI_CARD, lore_entries: 3 });
    await writeFromCard('j1', written({ opening: OPENING, card_shortened: false }));
    await refusePortrait();
    await tick('Aggiungi anche le 3 voci di lore della card');
    await save();
    backend
      .expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters')
      .flush({ id: 'c1', first_name: 'Dario', avatar_url: null, tags_job: null, primary_language: 'it' });
    await arrive();
    const scenario = backend.expectOne('/api/v1/scenarios');
    expect(scenario.request.body).toEqual({ ...OPENING, character_id: 'c1', language: 'it' });
    scenario.flush({ id: 's1' });
    await arrive();

    // The lore can take a while, and the page of the character does not wait for it.
    const lore = backend.expectOne('/api/v1/characters/c1/lore/import');
    await openCharacter(stored('c1', 'Dario'));
    expect(root.textContent).toContain('Ho salvato anche lo scenario.');
    expect(root.textContent).toContain('Aggiungo le voci di lore della card.');
    lore.flush({ book: {}, report: { entries: 3, disabled: 0, left_out: 0 } });
    await arrive();
    expect(root.textContent).toContain('Ho aggiunto 3 voci di lore della card.');
    await openCharacter(stored('c1', 'Dario'));
    expect(root.textContent).not.toContain('Ho aggiunto 3 voci di lore della card.');
  });

  it('gives the scenario the name that the user saves, and the lore only to that of the card (T-CHR-30)', async () => {
    await openNew();
    await pickCard({ ...AI_CARD, lore_entries: 3 });
    const opening = { ...OPENING, title: 'La notte di {{char}}' };
    await writeFromCard('j1', written({ opening, card_shortened: false }));
    await refusePortrait();
    const outcome = (): string => root.querySelector('lyr-ai-card-outcome')?.textContent ?? '';
    expect(outcome()).toContain('Dario scrive durante la pausa.');
    await tick('Aggiungi anche le 3 voci di lore della card');

    await type('#creator-first-name', 'Luca');
    expect(outcome()).toContain('Luca scrive durante la pausa.');
    expect(outcome()).toContain('Salva anche lo scenario «La notte di Luca»');
    expect(outcome()).toContain('Le voci di lore della card parlano di qualcun altro');
    expect(outcome()).not.toContain('Aggiungi anche');
    await save();
    backend
      .expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters')
      .flush({ id: 'c1', first_name: 'Luca', avatar_url: null, tags_job: null, primary_language: 'it' });
    await arrive();
    const scenario = backend.expectOne('/api/v1/scenarios');
    expect(scenario.request.body).toMatchObject({ ...opening, title: 'La notte di Luca' });
    scenario.flush({ id: 's1' });
    await arrive();
    backend.expectNone('/api/v1/characters/c1/lore/import');
  });

  it('saves neither when the user says no to the scenario and nothing of the lore (T-CHR-30)', async () => {
    await openNew();
    await pickCard({ ...AI_CARD, lore_entries: 3 });
    await writeFromCard('j1', written({ opening: OPENING, card_shortened: false }));
    await refusePortrait();
    await tick('Salva anche lo scenario «Il turno di notte»');
    await save();
    backend
      .expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters')
      .flush({ id: 'c1', first_name: 'Dario', avatar_url: null, tags_job: null, primary_language: 'it' });
    await arrive();
    backend.expectNone('/api/v1/scenarios');
    backend.expectNone('/api/v1/characters/c1/lore/import');
  });

  it('gives the scenario back with the form it was written for (T-CHR-30)', async () => {
    const offered = 'Salva anche lo scenario «Il turno di notte»';
    await openNew();
    await pickCard();
    await writeFromCard('j1', written({ opening: OPENING, card_shortened: false }));
    await refusePortrait();
    expect(root.textContent).toContain(offered);

    press('Parti da una descrizione');
    await settle();
    press('Togli la card');
    await settle();
    await describeWith('Un cuoco di 45 anni.', 'j2');
    await endJob('j2', ended('j2', 'character_draft', 'completed', written()));
    await refusePortrait();
    expect(root.textContent).not.toContain(offered);

    press(RESTORE);
    await settle();
    expect(root.textContent).toContain(offered);
  });

  it('keeps the ticks of the scenario and of the lore when a change to the form is undone (T-CHR-30)', async () => {
    const scenario = 'Salva anche lo scenario «Il turno di notte»';
    const lore = 'Aggiungi anche le 3 voci di lore della card';
    await openNew();
    await pickCard({ ...AI_CARD, lore_entries: 3 });
    await writeFromCard('j1', written({ opening: OPENING, card_shortened: false }));
    await refusePortrait();
    await type('#creator-assist', 'Fallo più ironico.');
    press('Cambia questa scheda');
    await settle();
    backend.expectOne('/api/v1/characters/drafts').flush(queued('j2', 'character_draft'));
    await arrive();
    const card = { ...DRAFT_CARD, identity: { ...DRAFT_CARD.identity, occupation: 'Comico' } };
    const change = written({ card, proposed_fields: ['identity.occupation'] });
    await endJob('j2', ended('j2', 'character_draft', 'completed', change));
    await tick(scenario);
    await tick(lore);

    press(RESTORE);
    await settle();
    expect(input('#creator-occupation').value).not.toBe('Comico');
    expect([choice(scenario).checked, choice(lore).checked]).toEqual([false, true]);
  });

  it('does not hold the refusal of one card against the next (T-CHR-30)', async () => {
    const detail = 'Il testo della card parla di un minore o di bambini. Lyrveil crea solo personaggi adulti.';
    const refusal = (): string | undefined =>
      root.querySelector('lyr-describe-character [role="alert"]')?.textContent?.trim();
    const refuse = async (): Promise<void> => {
      press('Crea personaggio');
      await settle();
      backend
        .expectOne('/api/v1/characters/drafts')
        .flush({ code: 'CONTENT_POLICY_BLOCKED', detail }, { status: 422, statusText: 'Unprocessable Content' });
      await arrive();
      expect(refusal()).toBe(detail);
    };
    await openNew();
    await pickCard();
    await refuse();
    // The reason is needed while the text is corrected.
    await type('lyr-ai-card-panel textarea', 'Name: Dario Venturi');
    expect(refusal()).toBe(detail);
    press('Togli la card');
    await settle();
    expect(refusal()).toBeUndefined();

    await pickCard();
    await refuse();
    await pickCard({ ...AI_CARD, name: 'Luna Moretti', first_name: 'Luna', text: 'Name: Luna Moretti' });
    expect(refusal()).toBeUndefined();
  });

  it('says that the picture of the card went with the page, before and after the save (T-CHR-30)', async () => {
    await openNew();
    await pickCard();
    await usePictureOfCard();
    await writeFromCard('j1', written({ opening: null, card_shortened: false }));
    const panel = (): string => root.querySelector('lyr-portrait-panel')?.textContent ?? '';
    expect(panel()).not.toContain("non c'è più");

    await openNew();
    expect(root.querySelector('[data-testid="portrait"]')).toBeNull();
    expect(panel()).toContain("l'immagine che avevi scelto per il ritratto non c'è più");
    await save();
    backend
      .expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters')
      .flush({ id: 'c1', first_name: 'Dario', avatar_url: null, tags_job: null, primary_language: 'it' });
    await arrive();
    await openCharacter(stored('c1', 'Dario'));
    expect(root.textContent).toContain('la sua immagine non è stata aggiunta');
  });

  it('keeps the corrected text of the card over a reload, without its picture (T-CHR-30)', async () => {
    await openNew();
    await pickCard();
    await usePictureOfCard();
    const text = 'Name: Dario Venturi\n\nCorretto.';
    await type('lyr-ai-card-panel textarea', text);
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(false);

    await openNew();
    expect(input('lyr-ai-card-panel textarea').value).toBe(text);
    expect(button('Scegli di nuovo la card').disabled).toBe(false);
    press('Crea personaggio');
    await settle();
    const start = backend.expectOne('/api/v1/characters/drafts');
    expect(start.request.body).toMatchObject({ ai_card_text: text });
    start.flush(queued('j1', 'character_draft'));
    await arrive();
    await endJob('j1', ended('j1', 'character_draft', 'completed', written({ opening: null, card_shortened: false })));
    await refusePortrait();
    expect(root.textContent).toContain("L'immagine della card non c'è più");
  });

  it('keeps the scenario over a reload, without the lore that was only in the file (T-CHR-30)', async () => {
    await openNew();
    await pickCard({ ...AI_CARD, lore_entries: 1 });
    await writeFromCard('j1', written({ opening: OPENING, card_shortened: false }));
    await refusePortrait();
    await tick('Aggiungi anche la voce di lore della card');

    await openNew();
    expect(root.textContent).toContain('Le voci di lore della card non ci sono più');
    expect(root.textContent).not.toContain('Aggiungi anche la voce di lore');
    await save();
    backend
      .expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters')
      .flush({ id: 'c1', first_name: 'Dario', avatar_url: null, tags_job: null, primary_language: 'it' });
    await arrive();
    backend.expectOne('/api/v1/scenarios').flush({ id: 's1' });
    await arrive();
    backend.expectNone('/api/v1/characters/c1/lore/import');
  });

  it('puts back the image of the user that the picture of a card replaced (T-CHR-30)', async () => {
    await type('#creator-first-name', 'Alba');
    await type('#creator-age', '27');
    await choosePicture('lyr-portrait-panel', 'mia.png');
    press('Parti da una descrizione');
    await settle();
    await pickCard();
    await usePictureOfCard();
    await writeFromCard('j1', written({ opening: null, card_shortened: true }));
    expect(input('#creator-first-name').value).toBe('Dario');

    press(RESTORE);
    await settle();
    expect(input('#creator-first-name').value).toBe('Alba');
    expect(root.textContent).not.toContain('il modello ne ha letto solo la prima parte');
    await save();
    backend
      .expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters')
      .flush({ id: 'c1', avatar_url: null, tags_job: null });
    await arrive();
    const upload = backend.expectOne('/api/v1/characters/c1/assets');
    expect(((upload.request.body as FormData).get('file') as File).name).toBe('mia.png');
    upload.flush({ id: 'a1' });
    await arrive();
  });

  it('keeps a local draft of a new character until it is saved', async () => {
    await type('#creator-first-name', 'Alba');
    expect(JSON.parse(localStorage.getItem(DRAFT_KEY) ?? '{}')).toMatchObject({
      version: 1,
      model: { identity: { firstName: 'Alba' } },
    });
  });

  it('reads a draft from before the choice of the style and the opening question as an anime form', () => {
    const { renderStyle, ...before } = emptyModel().visual;
    expect(renderStyle).toBe('anime');
    localStorage.setItem(DRAFT_KEY, JSON.stringify({ version: 1, model: { ...emptyModel(), visual: before } }));
    expect(readDraft()).toEqual({
      model: emptyModel(),
      draftJobId: null,
      opening: false,
      description: '',
      pictureLook: null,
      aiCard: null,
      aiCardOrigin: null,
      cardJobId: null,
      portraits: NO_PORTRAITS,
    });
  });

  it('reads the look kept in a draft, and none from a value that is not one (T-CHR-25)', () => {
    const keep = (pictureLook: unknown): void =>
      localStorage.setItem(DRAFT_KEY, JSON.stringify({ version: 1, model: emptyModel(), pictureLook }));
    keep(LOOK);
    expect(readDraft()?.pictureLook).toEqual(LOOK);
    for (const broken of ['Capelli rossi.', {}, { ...LOOK, fields: 'hair' }, { ...LOOK, visual: null }]) {
      keep(broken);
      expect(readDraft()?.pictureLook, JSON.stringify(broken)).toBeNull();
    }
  });

  it('starts from the card that the import was given, with the form still behind (T-CHR-30)', async () => {
    const store = TestBed.inject(CharactersStore);
    // The screen is open on its form, where the router has nowhere to go.
    await type('#creator-first-name', 'Alba');
    store.offerAiCard(new File(['x'], 'dario.png', { type: 'image/png' }));
    await settle();
    expect(store.offeredAiCard()).toBeNull();
    const read = backend.expectOne('/api/v1/characters/ai-card');
    expect(root.querySelector('[data-testid="ai-card-state"]')?.textContent).toBe('Leggo la card…');
    read.flush({ ...AI_CARD, picture_state: 'none', picture: null });
    await arrive();
    const title = root.querySelector('#ai-card-title');
    expect(title?.textContent).toBe('Card di Dario Venturi');
    expect(document.activeElement).toBe(title);

    press('Torna alla scheda');
    await settle();
    expect(input('#creator-first-name').value).toBe('Alba');
  });

  it('stops the card that is being written for the one that the import was given (T-CHR-30)', async () => {
    await openNew();
    await describeWith('Un barista di 34 anni, calmo.', 'j1');
    TestBed.inject(CharactersStore).offerAiCard(new File(['x'], 'dario.png', { type: 'image/png' }));
    await settle();
    backend.expectOne('/api/v1/jobs/j1/cancel').flush({ id: 'j1', status: 'cancelled' });
    backend.expectOne('/api/v1/characters/ai-card').flush({ ...AI_CARD, picture_state: 'none', picture: null });
    await arrive();
    expect(button('Crea personaggio').disabled).toBe(false);
  });

  it('leaves the card that the import was given to the page of a new character (T-CHR-30)', async () => {
    await openCharacter(stored('c1', 'Dario'));
    TestBed.inject(CharactersStore).offerAiCard(new File(['x'], 'dario.png', { type: 'image/png' }));
    await settle();
    backend.expectNone('/api/v1/characters/ai-card');
    await openNew();
    backend.expectOne('/api/v1/characters/ai-card').flush({ ...AI_CARD, picture_state: 'none', picture: null });
    await arrive();
    expect(root.querySelector('#ai-card-title')?.textContent).toBe('Card di Dario Venturi');
  });

  it('reads the card of another application kept in a draft, and none from a value that is not one (T-CHR-30)', () => {
    const { picture, ...reading } = AI_CARD;
    expect(picture).not.toBeNull();
    const aiCard = { ...reading, original: AI_CARD.text, usePicture: true };
    const keep = (kept: object): void =>
      localStorage.setItem(DRAFT_KEY, JSON.stringify({ version: 1, model: emptyModel(), ...kept }));
    const names = { name: 'Dario Venturi', first_name: 'Dario' };
    const aiCardOrigin = { ...names, opening: OPENING, saveOpening: true, loreEntries: 3 };
    // The browser stores a file as an empty object, which is none.
    keep({ aiCard, aiCardOrigin: { ...aiCardOrigin, file: new File(['x'], 'dario.png') } });
    expect(readDraft()).toMatchObject({ aiCard, aiCardOrigin: { ...aiCardOrigin, file: null } });
    // A draft from before the first name was kept.
    keep({ aiCard, aiCardOrigin: { name: names.name, sameName: true } });
    expect(readDraft()?.aiCardOrigin).toMatchObject({ ...names, first_name: '' });
    for (const broken of ['Name: Mia', {}, { ...aiCard, text: 3 }, { ...aiCard, warnings: null }]) {
      keep({ aiCard: broken, aiCardOrigin: { name: 3 } });
      expect(readDraft(), JSON.stringify(broken)).toMatchObject({ aiCard: null, aiCardOrigin: null });
    }
  });
});
