import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { GalleryScreen } from './gallery-screen';
import { GalleryImage } from './gallery.model';

function image(id: string, overrides: Partial<GalleryImage> = {}): GalleryImage {
  return {
    id,
    message_id: 'm1',
    conversation_id: 'c1',
    character_id: 'ch1',
    purpose: 'chat',
    width: 832,
    height: 1216,
    user_request: `foto ${id}`,
    aspect: 'portrait',
    outfit_key: 'usual',
    prompt_positive: `positive ${id}`,
    prompt_negative: 'negative',
    seed: 1001,
    steps: 28,
    cfg: 5,
    profile_id: 'fake',
    quality_preset: 'alta',
    workflow_id: 'w',
    scene: {},
    created_at: '2026-11-07T21:13:00.000Z',
    url: `/media/images/${id}/original`,
    thumbnail_url: `/media/images/${id}/thumbnail`,
    ...overrides,
  };
}

const originalDialog = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };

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
  HTMLDialogElement.prototype.showModal = originalDialog.showModal;
  HTMLDialogElement.prototype.close = originalDialog.close;
});

describe('GalleryScreen', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<GalleryScreen>;
  let root: HTMLElement;

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  async function open(items: readonly GalleryImage[]): Promise<void> {
    fixture = TestBed.createComponent(GalleryScreen);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    backend.expectOne((request) => request.url === '/api/v1/images').flush({ items, next_cursor: null });
    backend.expectOne('/api/v1/characters').flush({
      items: [{ id: 'ch1', full_name: 'Aiko', avatar_url: '/media/assets/a1/thumbnail' }],
    });
    await settle();
  }

  const thumbnail = (index: number): HTMLButtonElement => {
    const found = root.querySelectorAll<HTMLButtonElement>('ul[aria-label="Immagini"] button')[index];
    if (found === undefined) {
      throw new Error(`no thumbnail ${index}`);
    }
    return found;
  };

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting(), provideRouter([])] });
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    fixture.destroy();
    backend.verify();
  });

  it('is titled Immagini and lists the thumbnails in a named grid', async () => {
    await open([image('1'), image('2')]);
    expect(root.querySelector('h1')?.textContent?.trim()).toBe('Immagini');
    expect(thumbnail(0).getAttribute('aria-label')).toBe("Apri l'immagine: foto 1");
    expect(thumbnail(1).querySelector('img')?.getAttribute('src')).toBe('/media/images/2/thumbnail');
  });

  it('opens the lightbox with the character, date and type, and folds the technical data in Dettagli tecnici', async () => {
    await open([image('1')]);
    thumbnail(0).click();
    await settle();

    const dialog = root.querySelector('dialog') as HTMLDialogElement;
    expect(dialog.hasAttribute('open')).toBe(true);
    expect(dialog.querySelector('h2')?.textContent?.trim()).toBe('Aiko');
    expect(dialog.querySelector('ob-avatar img')?.getAttribute('src')).toBe('/media/assets/a1/thumbnail');
    const meta = dialog.querySelector('.lb-meta')?.textContent?.replace(/\s+/g, ' ').trim() ?? '';
    expect(meta).toMatch(/^.+, \d{2}:\d{2} · , Conversazione$/);
    expect(dialog.querySelector('img.original')?.getAttribute('src')).toBe('/media/images/1/original');

    const details = dialog.querySelector('details') as HTMLDetailsElement;
    expect(details.open).toBe(false);
    expect(details.querySelector('summary')?.textContent?.trim()).toBe('Dettagli tecnici');
    expect(details.querySelector('[data-testid="gallery-seed"]')?.textContent?.trim()).toBe('1001');
    expect(details.textContent).toContain('positive 1');
    expect(details.textContent).toContain('fake · alta');
  });

  it('offers Rigenera only for an image of a chat', async () => {
    await open([image('1'), image('2', { conversation_id: null, message_id: null, purpose: 'avatar' })]);
    thumbnail(0).click();
    await settle();
    const dialog = root.querySelector('dialog') as HTMLDialogElement;
    const names = (): (string | null)[] =>
      [...dialog.querySelectorAll('.lb-actions button')].map((button) => button.getAttribute('aria-label'));
    expect(names()).toEqual(['Rigenera', 'Elimina']);
    thumbnail(1).click();
    await settle();
    expect(names()).toEqual(['Elimina']);
  });

  it('asks before deleting and puts the focus on Annulla', async () => {
    await open([image('1')]);
    document.body.append(root);
    thumbnail(0).click();
    await settle();
    const dialog = root.querySelector('dialog') as HTMLDialogElement;
    dialog.querySelector<HTMLButtonElement>('.lb-actions button[aria-label="Elimina"]')?.click();
    await settle();
    const group = dialog.querySelector('[role="group"]');
    expect(group?.getAttribute('aria-label')).toBe('Eliminare questa immagine per sempre?');
    expect(document.activeElement?.textContent?.trim()).toBe('Annulla');
    backend.expectNone((request) => request.method === 'DELETE');
    root.remove();
  });
});
