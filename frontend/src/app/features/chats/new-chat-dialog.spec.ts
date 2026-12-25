// The "Nuova conversazione" dialog: the switch **Memoria condivisa**, off at every opening, what a start sends, and the
// style of the pictures of a character made in its short form.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { Persona } from '../personas/persona.model';
import { Character } from './chats.model';
import { NewChatDialog } from './new-chat-dialog';

const CHARACTER: Character = {
  id: 'c1',
  first_name: 'Alba',
  last_name: null,
  full_name: 'Alba',
  age: 30,
  grammatical_gender: 'femminile',
  primary_language: 'it',
  status: 'active',
  created_at: '2026-12-24T10:00:00.000Z',
  updated_at: '2026-12-24T10:00:00.000Z',
};

const PERSONA: Persona = {
  id: 'p1',
  name: 'Marco',
  grammatical_gender: 'maschile',
  age: 32,
  appearance: '',
  about: '',
  is_default: true,
  status: 'active',
  conversation_count: 0,
  created_at: '2026-12-24T10:00:00.000Z',
  updated_at: '2026-12-24T10:00:00.000Z',
};

const isStart = (request: { method: string; url: string }): boolean =>
  request.method === 'POST' && request.url === '/api/v1/conversations';
const isRead =
  (path: string) =>
  (request: { method: string; url: string }): boolean =>
    request.method === 'GET' && request.url === `/api/v1/${path}`;

describe('NewChatDialog', () => {
  const original = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };
  let fixture: ComponentFixture<NewChatDialog>;
  let backend: HttpTestingController;
  let root: HTMLElement;

  beforeAll(() => {
    // jsdom does not implement modal dialogs: the stubs keep the attribute and the close event of a browser.
    HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
      this.setAttribute('open', '');
    };
    HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
      this.removeAttribute('open');
      this.dispatchEvent(new Event('close'));
    };
  });

  afterAll(() => {
    HTMLDialogElement.prototype.showModal = original.showModal;
    HTMLDialogElement.prototype.close = original.close;
  });

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting(), provideRouter([])] });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(NewChatDialog);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
  });

  afterEach(() => {
    backend.verify();
  });

  /** Lets the pending promises finish (a macrotask flushes the chain of a request) and renders. */
  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  const dialog = (): HTMLDialogElement => root.querySelector('dialog') as HTMLDialogElement;
  const share = (): HTMLInputElement => dialog().querySelector('input[role="switch"]') as HTMLInputElement;
  const textOf = (id: string | null): string | undefined =>
    dialog().querySelector(`#${id ?? 'none'}`)?.textContent?.trim();

  async function open(): Promise<void> {
    const opening = fixture.componentInstance.open();
    backend.expectOne(isRead('characters')).flush({ items: [CHARACTER] });
    backend.expectOne(isRead('scenarios')).flush({ items: [] });
    backend.expectOne(isRead('personas')).flush({ items: [PERSONA] });
    await opening;
    await settle();
  }

  /** Presses **Inizia conversazione**, lets the server accept, and returns the body it received. */
  async function start(): Promise<unknown> {
    [...dialog().querySelectorAll<HTMLButtonElement>('button')]
      .find((item) => item.textContent?.trim() === 'Inizia conversazione')
      ?.click();
    const request = backend.expectOne(isStart);
    request.flush({ id: 'k1' });
    await settle();
    backend.expectOne(isRead('conversations')).flush({ items: [] });
    await settle();
    return request.request.body;
  }

  it('starts a chat with shared memory only when its switch is on, and opens with the switch off', async () => {
    await open();
    expect(textOf(share().getAttribute('aria-labelledby'))).toBe('Memoria condivisa');
    expect(textOf(share().getAttribute('aria-describedby'))).toContain('usano i ricordi l\'una dell\'altra');
    expect(share().checked).toBe(false);

    share().click();
    await settle();
    expect(share().checked).toBe(true);
    expect(await start()).toEqual({
      character_id: 'c1',
      language: null,
      scenario_id: null,
      persona_id: 'p1',
      persona_note: null,
      shares_memory: true,
    });
    expect(dialog().open).toBe(false);

    await open();
    expect(share().checked).toBe(false);
    expect(await start()).toMatchObject({ character_id: 'c1', shares_memory: false });
  });

  it('sends the style chosen for the pictures of a new character, anime unless the user picks the other', async () => {
    const press = async (text: string): Promise<void> => {
      [...dialog().querySelectorAll<HTMLButtonElement>('button')].find((item) => item.textContent?.trim() === text)?.click();
      await settle();
    };
    const fill = (id: string, value: string): void => {
      const field = dialog().querySelector(`#${id}`) as HTMLInputElement;
      field.value = value;
      field.dispatchEvent(new Event('input', { bubbles: true }));
    };
    const create = async (): Promise<unknown> => {
      fill('character-first-name', 'Alba');
      fill('character-age', '30');
      await settle();
      await press('Salva personaggio');
      const request = backend.expectOne((r) => r.method === 'POST' && r.url === '/api/v1/characters');
      request.flush(CHARACTER);
      await settle();
      return request.request.body;
    };
    await open();
    await press('Nuovo personaggio');
    expect(await create()).toMatchObject({ first_name: 'Alba', visual: { render_style: 'anime' } });

    await press('Nuovo personaggio');
    await press('Realistico');
    // The choice asks which image models are in place; none is named here, so it adds no line.
    backend.expectOne(isRead('settings/models')).flush({ active: { realistic_image: 'foto' }, image: [] });
    await settle();
    expect(await create()).toMatchObject({ visual: { render_style: 'realistic' } });

    // The next form starts from anime again.
    await press('Nuovo personaggio');
    const pressed = [...dialog().querySelectorAll('[aria-pressed="true"]')].map((item) => item.textContent?.trim());
    expect(pressed).toEqual(['Anime']);
  });
});
