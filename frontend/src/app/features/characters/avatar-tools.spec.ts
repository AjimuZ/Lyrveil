import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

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
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClient(), provideHttpClientTesting()] });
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

  it('remembers the drawing queued by the save of a card import', async () => {
    const saved = store.createFromImport({ identity: {} }, 'i4', true);
    backend.expectOne('/api/v1/characters').flush({ ...CHARACTER, avatar_job: QUEUED });
    await saved;

    expect(store.avatarJob('c9')).toBe('j1');
  });
});
