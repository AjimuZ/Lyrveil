import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { CardActions } from './card-actions';
import { CharactersStore } from './characters-store';

@Component({ selector: 'lyr-stub', template: '' })
class Stub {}

describe('CardActions', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<CardActions>;
  let root: HTMLElement;
  let router: Router;

  /** Waits for the requests that were answered and renders until the screen stops changing. */
  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      fixture.detectChanges();
    }
  }

  /**
   * Picks `file` as a browser does: the input holds it, then `change` fires. A request it starts is still pending
   * afterwards, so the caller answers it before it settles.
   */
  function pick(name: string, type: string, content: string): void {
    const input = root.querySelector<HTMLInputElement>('#character-import-file');
    if (input === null) {
      throw new Error('no import input');
    }
    const file = new File([content], name, { type });
    Object.defineProperty(input, 'files', { configurable: true, value: { length: 1, item: () => file } });
    input.dispatchEvent(new Event('change', { bubbles: true }));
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

  /** Replaces the browser's save step, since jsdom has no object URLs and would only log a refused navigation. */
  function catchSaves(): { names: string[] } {
    const saved = { names: [] as string[] };
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: vi.fn(() => 'blob:test') });
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn() });
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      saved.names.push(this.download);
    });
    return saved;
  }

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([
          { path: 'characters/new', component: Stub },
          { path: 'characters/:id/edit', component: Stub },
        ]),
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    router = TestBed.inject(Router);
    fixture = TestBed.createComponent(CardActions);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
  });

  afterEach(() => {
    backend.verify();
    vi.restoreAllMocks();
  });

  it('imports a JSON file through the native route as multipart and opens the character', async () => {
    const navigate = vi.spyOn(router, 'navigate').mockResolvedValue(true);
    pick('mara.lyrveil-character.json', 'application/json', '{"format":"lyrveil.character","format_version":1}');
    const request = await vi.waitFor(() => backend.expectOne('/api/v1/characters/import'));
    expect(request.request.method).toBe('POST');
    expect((request.request.body as FormData).get('file')).toBeInstanceOf(File);
    request.flush({ character: { id: 'c9' }, assets_imported: 0, assets_without_data: 0, avatar_job: null });
    await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith(['/characters', 'c9', 'edit']));
  });

  it('imports a character picture through the same route and opens the character', async () => {
    const navigate = vi.spyOn(router, 'navigate').mockResolvedValue(true);
    pick('Mara.lyrveil.png', 'image/png', 'PNG');
    const request = await vi.waitFor(() => backend.expectOne('/api/v1/characters/import'));
    expect(((request.request.body as FormData).get('file') as File).name).toBe('Mara.lyrveil.png');
    request.flush({ character: { id: 'c7' }, assets_imported: 1, assets_without_data: 0, avatar_job: null });
    await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith(['/characters', 'c7', 'edit']));
  });

  it('opens the Creator of a new character with the card of another application (T-CHR-30)', async () => {
    pick('Mia.png', 'image/png', 'PNG');
    const request = await vi.waitFor(() => backend.expectOne('/api/v1/characters/import'));
    const problem = { code: 'CHARACTER_CARD', detail: "Questa è una character card di un'altra app." };
    request.flush(problem, { status: 422, statusText: 'Unprocessable Entity' });
    await vi.waitFor(() => expect(router.url).toBe('/characters/new'));
    await settle();
    expect(TestBed.inject(CharactersStore).offeredAiCard()?.name).toBe('Mia.png');
    expect(root.querySelector('[role="alert"]')).toBeNull();
  });

  it('shows the Italian reason of a refused file and opens nothing', async () => {
    const navigate = vi.spyOn(router, 'navigate').mockResolvedValue(true);
    pick('altra-app.png', 'image/png', 'PNG');
    const request = await vi.waitFor(() => backend.expectOne('/api/v1/characters/import'));
    request.flush(
      { code: 'IMPORT_INVALID', detail: "L'immagine non contiene un personaggio di Lyrveil." },
      { status: 422, statusText: 'Unprocessable Entity' },
    );
    await settle();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain("L'immagine non contiene un personaggio di Lyrveil.");
    expect(navigate).not.toHaveBeenCalled();
  });

  it('offers the import and no export for a screen without a stored character', () => {
    expect(root.querySelector('label[for="character-import-file"]')?.textContent?.trim()).toBe('Importa un personaggio');
    expect(root.textContent).not.toContain('Esporta');
  });

  it('exports the character picture and the JSON file with all the images, under the names the server gives', async () => {
    fixture.componentRef.setInput('characterId', 'c1');
    fixture.detectChanges();
    const saved = catchSaves();

    button('Esporta come immagine').click();
    const picture = await vi.waitFor(() => backend.expectOne((item) => item.url === '/api/v1/characters/c1/export'));
    expect(picture.request.params.get('format')).toBe('png');
    expect(picture.request.params.get('include_assets')).toBe('true');
    picture.flush(new Blob([new Uint8Array([1])], { type: 'image/png' }), {
      headers: { 'Content-Disposition': 'attachment; filename="mara.lyrveil.png"' },
    });
    await vi.waitFor(() => expect(saved.names).toEqual(['mara.lyrveil.png']));
    await settle();

    button('Esporta come file JSON').click();
    const json = await vi.waitFor(() => backend.expectOne((item) => item.url === '/api/v1/characters/c1/export'));
    expect(json.request.params.get('format')).toBe('json');
    expect(json.request.params.get('include_assets')).toBe('true');
    json.flush(new Blob(['{}'], { type: 'application/json' }));
    await vi.waitFor(() => expect(saved.names).toEqual(['mara.lyrveil.png', 'personaggio.lyrveil-character.json']));
  });

  it('shows the reason the server gives when the character has no primary avatar for the picture', async () => {
    fixture.componentRef.setInput('characterId', 'c1');
    fixture.detectChanges();
    const saved = catchSaves();
    const reason = 'Il personaggio non ha un avatar principale: scegline uno, oppure esporta il file JSON.';

    button('Esporta come immagine').click();
    const request = await vi.waitFor(() => backend.expectOne((item) => item.url === '/api/v1/characters/c1/export'));
    request.flush(new Blob([JSON.stringify({ code: 'CONFLICT', detail: reason })], { type: 'application/problem+json' }), {
      status: 409,
      statusText: 'Conflict',
    });
    await vi.waitFor(async () => {
      await settle();
      expect(root.querySelector('[role="alert"]')?.textContent).toContain(reason);
    });
    expect(saved.names).toEqual([]);
  });
});
