import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { CharacterAsset } from './asset.model';
import { AvatarTools, GENERATION_POLL_MS } from './avatar-tools';
import { CharactersStore } from './characters-store';

const CHARACTER = {
  id: 'c9',
  first_name: 'Vera',
  last_name: 'Lanza',
  full_name: 'Vera Lanza',
  age: 29,
  grammatical_gender: 'femminile',
  primary_language: 'it',
  status: 'active',
  created_at: '2026-12-17T10:00:00.000Z',
  updated_at: '2026-12-17T10:00:00.000Z',
  occupation: null,
  avatar_url: null,
};

const QUEUED = { id: 'j1', kind: 'image_request', status: 'queued', queue_position: 2 };

const AVATAR: CharacterAsset = {
  id: 'a1',
  character_id: 'c9',
  kind: 'avatar',
  source: 'generated',
  media_type: 'image/png',
  width: 1024,
  height: 1024,
  byte_size: 2048,
  crop: null,
  is_primary: true,
  created_at: '2026-12-17T10:01:00.000Z',
  url: '/api/v1/media/assets/a1',
  thumbnail_url: '/api/v1/media/assets/a1/thumbnail',
};

/** `GET /jobs/{id}` of the drawing, in `status` at `stage`. */
function job(status: string, stage: string, position: number) {
  return {
    ...QUEUED,
    status,
    stage,
    queue_position: position,
    attempt: 0,
    max_attempts: 2,
    error_code: null,
    error_detail: null,
    result: null,
  };
}

describe('AvatarTools and the avatar drawing an import queued (ADR 0066)', () => {
  let backend: HttpTestingController;
  let store: CharactersStore;
  let fixture: ComponentFixture<AvatarTools> | null = null;

  /** Lets the pending promises finish and renders. */
  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture?.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture?.detectChanges();
    }
  }

  function open(characterId: string): HTMLElement {
    fixture = TestBed.createComponent(AvatarTools);
    fixture.componentRef.setInput('characterId', characterId);
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  const status = (root: HTMLElement): string | null =>
    root.querySelector('[data-testid="avatar-generation"]')?.textContent?.trim() ?? null;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClient(), provideHttpClientTesting(), provideRouter([])] });
    backend = TestBed.inject(HttpTestingController);
    store = TestBed.inject(CharactersStore);
    fixture = null;
  });

  afterEach(() => {
    fixture?.destroy();
    backend.verify();
  });

  /** Imports a native file whose answer carries `avatarJob`. */
  async function importNative(avatarJob: typeof QUEUED | null): Promise<void> {
    const imported = store.importNative(new File(['{}'], 'vera.lyrveil-character.json'));
    backend.expectOne('/api/v1/characters/import').flush({
      character: CHARACTER,
      assets_imported: 0,
      assets_without_data: 0,
      avatar_job: avatarJob,
    });
    await imported;
  }

  it('follows the drawing as soon as the tools open, then shows the new avatar and forgets the job', async () => {
    await importNative(QUEUED);
    expect(store.avatarJob('c9')).toBe('j1');

    const root = open('c9');
    backend.expectOne('/api/v1/characters/c9/assets?kind=avatar').flush({ items: [] });
    // The job is read at once, not after a poll.
    backend.expectOne('/api/v1/jobs/j1').flush(job('queued', 'prompt', 2));
    await settle();
    expect(status(root)).toBe('In coda: posizione 2');
    expect(root.querySelector<HTMLButtonElement>('button.ob-btn--secondary')?.disabled).toBe(true);

    await new Promise((resolve) => setTimeout(resolve, GENERATION_POLL_MS + 50));
    backend.expectOne('/api/v1/jobs/j1').flush(job('completed', 'persist', 0));
    await settle();
    backend.expectOne('/api/v1/characters/c9/assets?kind=avatar').flush({ items: [AVATAR] });
    await settle();

    expect(status(root)).toBeNull();
    expect(root.querySelector('img')?.getAttribute('src')).toContain('/media/assets/a1');
    expect(store.avatarJob('c9')).toBeUndefined();
  });

  it('says which pictures may be uploaded, beside the file choice (T-CHR-22)', () => {
    const root = open('c9');
    backend.expectOne('/api/v1/characters/c9/assets?kind=avatar').flush({ items: [] });
    const notice = root.querySelector(`#${root.querySelector('#avatar-file')?.getAttribute('aria-describedby')}`);
    expect(notice?.textContent).toContain('Carica solo immagini che hai il diritto di usare.');
    expect(notice?.textContent).toContain('Non usare foto di persone reali senza il loro consenso.');
  });

  it('leads to the download when the image model is not there, and not after another failure', async () => {
    const failed = { ...job('failed', 'prompt', 0), error_code: 'MODEL_FILE_MISSING', error_detail: 'Manca il file.' };
    await importNative(QUEUED);
    const root = open('c9');
    backend.expectOne('/api/v1/characters/c9/assets?kind=avatar').flush({ items: [] });
    backend.expectOne('/api/v1/jobs/j1').flush(failed);
    await settle();
    const alert = root.querySelector('[role="alert"]');
    expect(alert?.textContent).toContain('Manca il file.');
    expect(alert?.querySelector('a')?.getAttribute('href')).toBe('/settings/models');
    expect(alert?.querySelector('a')?.textContent).toBe('Apri Modelli AI');

    root.querySelector<HTMLButtonElement>('button.ob-btn--secondary')?.click();
    backend.expectOne('/api/v1/characters/c9/assets/generate').flush({ job: QUEUED });
    await new Promise((resolve) => setTimeout(resolve, GENERATION_POLL_MS + 50));
    backend.expectOne('/api/v1/jobs/j1').flush({ ...failed, error_code: 'INTERNAL', error_detail: 'Riprova.' });
    await settle();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('Riprova.');
    expect(root.querySelector('[role="alert"] a')).toBeNull();
  });

  it('keeps the job for the next tools when the screen is left before the drawing ends', async () => {
    await importNative(QUEUED);
    open('c9');
    backend.expectOne('/api/v1/characters/c9/assets?kind=avatar').flush({ items: [] });
    backend.expectOne('/api/v1/jobs/j1').flush(job('running', 'render', 0));
    await settle();

    fixture?.destroy();
    fixture = null;

    expect(store.avatarJob('c9')).toBe('j1');
  });

  it('reads no job for an import that brought its avatar', async () => {
    await importNative(null);
    expect(store.avatarJob('c9')).toBeUndefined();

    const root = open('c9');
    backend.expectOne('/api/v1/characters/c9/assets?kind=avatar').flush({ items: [AVATAR] });
    await settle();

    expect(status(root)).toBeNull();
    backend.expectNone('/api/v1/jobs/j1');
  });
});

describe('AvatarTools and the deletion of a variant', () => {
  const LIST = '/api/v1/characters/c9/assets?kind=avatar';
  const variant = (id: string, overrides: Partial<CharacterAsset> = {}): CharacterAsset => ({
    ...AVATAR,
    id,
    is_primary: false,
    ...overrides,
  });
  const DRAWN = variant('a2');
  const UPLOADED = variant('a3', { source: 'upload' });
  const CROPPED = variant('a4', { crop: { source_asset_id: 'a2', x: 0, y: 0, width: 512, height: 512 } });

  let backend: HttpTestingController;
  let fixture: ComponentFixture<AvatarTools>;
  let root: HTMLElement;

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  const named = (name: string): HTMLButtonElement | undefined =>
    [...root.querySelectorAll('button')].find(
      (item) => (item.getAttribute('aria-label') ?? item.textContent?.trim()) === name,
    );
  const button = (name: string): HTMLButtonElement => {
    const found = named(name);
    if (found === undefined) {
      throw new Error(`no button ${name}`);
    }
    return found;
  };
  const question = (): string | undefined => root.querySelector('#avatar-delete-question')?.textContent?.trim();

  beforeEach(async () => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClient(), provideHttpClientTesting(), provideRouter([])] });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(AvatarTools);
    fixture.componentRef.setInput('characterId', 'c9');
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    backend.expectOne(LIST).flush({ items: [AVATAR, DRAWN, UPLOADED, CROPPED] });
    await settle();
  });

  afterEach(() => {
    fixture.destroy();
    backend.verify();
  });

  it('offers no deletion of the primary avatar and says how to get there', () => {
    expect(named('Elimina la variante 1')).toBeUndefined();
    expect(named('Elimina la variante 2')).toBeDefined();
    expect(root.textContent).toContain("Per eliminare l'avatar principale, scegli prima un'altra variante come principale.");
  });

  it('says what each deletion loses, and Annulla changes nothing and gives the focus back', async () => {
    button('Elimina la variante 2').click();
    await settle();
    expect(question()).toBe("Eliminare la variante 2? L'immagine disegnata resta in Immagini.");
    expect(button('Elimina la variante 2').getAttribute('aria-expanded')).toBe('true');
    expect(document.activeElement).toBe(button('Annulla'));

    button('Annulla').click();
    await settle();
    expect(question()).toBeUndefined();
    expect(document.activeElement).toBe(button('Elimina la variante 2'));

    // An uploaded image and a crop, even of a drawn image, have files that go with the variant.
    for (const n of [3, 4]) {
      button(`Elimina la variante ${n}`).click();
      await settle();
      expect(question()).toBe(`Eliminare la variante ${n} per sempre?`);
    }
  });

  it('deletes the confirmed variant, closes its crop and reads the list again', async () => {
    button('Ritaglia la variante 3').click();
    button('Elimina la variante 3').click();
    await settle();
    expect(root.querySelector('#avatar-crop-title')).not.toBeNull();

    button('Sì, elimina').click();
    const request = backend.expectOne('/api/v1/characters/c9/assets/a3');
    expect(request.request.method).toBe('DELETE');
    request.flush(null, { status: 204, statusText: 'No Content' });
    await settle();
    backend.expectOne(LIST).flush({ items: [AVATAR, DRAWN, CROPPED] });
    await settle();

    expect(root.querySelectorAll('.variant')).toHaveLength(3);
    expect(question()).toBeUndefined();
    expect(root.querySelector('#avatar-crop-title')).toBeNull();
    expect(root.querySelector('[role="alert"]')).toBeNull();
    expect(document.activeElement).toBe(root.querySelector('#avatar-title'));
  });

  it('shows a refusal and the list as it is now when another window made the variant primary', async () => {
    button('Elimina la variante 2').click();
    await settle();
    button('Sì, elimina').click();
    backend
      .expectOne('/api/v1/characters/c9/assets/a2')
      .flush({ code: 'CONFLICT', detail: 'Scegli prima un altro avatar.' }, { status: 409, statusText: 'Conflict' });
    await settle();
    backend.expectOne(LIST).flush({
      items: [{ ...AVATAR, is_primary: false }, { ...DRAWN, is_primary: true }, UPLOADED, CROPPED],
    });
    await settle();

    expect(root.querySelector('[role="alert"]')?.textContent).toContain("L'operazione non è possibile");
    expect(question()).toBeUndefined();
    expect(named('Elimina la variante 2')).toBeUndefined();
    expect(named('Elimina la variante 1')).toBeDefined();
  });
});
