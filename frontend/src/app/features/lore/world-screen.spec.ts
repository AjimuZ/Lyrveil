// The screen of one world: after a copy it opens the copy, in an editor of its own (T-LOR-13), and it asks before a
// proposal of the text model is lost (T-LOR-16).
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { Router, provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { LoreBook, LoreEntry } from './lore.model';
import { StoryWriter } from './story-writer';
import { WorldScreen } from './world-screen';

const NOW = '2026-12-26T10:00:00.000Z';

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

function entry(id: string, bookId: string): LoreEntry {
  return {
    id,
    book_id: bookId,
    title: `Voce ${id}`,
    content: 'Un faro bianco.',
    keys: ['faro'],
    secondary_keys: [],
    exclude_keys: [],
    case_sensitive: false,
    constant: false,
    enabled: true,
    priority: 0,
    insertion_order: 100,
    note: '',
    never_inserted: false,
    created_at: NOW,
    updated_at: NOW,
  };
}

describe('WorldScreen', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<WorldScreen>;
  let root: HTMLElement;

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      fixture.detectChanges();
    }
  }

  /** Shows the world that the route names and answers the reads of its editor. */
  async function show(shown: LoreBook, entries: readonly LoreEntry[]): Promise<void> {
    fixture.componentRef.setInput('id', shown.id);
    fixture.detectChanges();
    backend.expectOne(`/api/v1/lore/books/${shown.id}`).flush(shown);
    backend.expectOne(`/api/v1/lore/books/${shown.id}/entries`).flush({ items: entries });
    await settle();
    backend.expectOne(`/api/v1/lore/books/${shown.id}/links`).flush({ items: [] });
    for (const path of ['characters', 'scenarios', 'conversations']) {
      backend.expectOne((request) => request.url === `/api/v1/${path}`).flush({ items: [] });
    }
    await settle();
  }

  const nameField = (): string | undefined => root.querySelector<HTMLInputElement>('#book-name')?.value;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting(), provideRouter([])] });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(WorldScreen);
    root = fixture.nativeElement as HTMLElement;
  });

  afterEach(() => backend.verify());

  it('opens the copy of a world with the data of the copy', async () => {
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigate').mockResolvedValue(true);
    await show(world('w1', 'Aldara'), [entry('a', 'w1')]);
    expect(nameField()).toBe('Aldara');

    const duplicate = [...root.querySelectorAll('button')].find((item) => item.textContent?.trim() === 'Duplica');
    duplicate?.click();
    backend.expectOne('/api/v1/lore/books/w1/duplicate').flush(world('w2', 'Aldara (copia)'));
    await vi.waitFor(() => expect(navigate).toHaveBeenCalledExactlyOnceWith(['/worlds', 'w2']));

    // The route names the copy, and the screen is the same one.
    await show(world('w2', 'Aldara (copia)'), [entry('b', 'w2')]);
    expect(nameField()).toBe('Aldara (copia)');
    expect(root.querySelectorAll('lyr-book-editor')).toHaveLength(1);
    expect(root.textContent).toContain('Voce b');
    expect(root.textContent).not.toContain('Voce a');
  });

  it('holds something unsaved while a proposal is on show', async () => {
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(false);
    await show(world('w1', 'Aldara'), []);
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(false);
    (fixture.debugElement.query(By.directive(StoryWriter)).componentInstance as StoryWriter).written.emit({
      task: 'entries',
      entries: [{ title: 'La locanda', content: 'La gestisce Oreste.', keys: ['locanda'] }],
      left_out: { blocked: 0, repeated: 0, unusable: 0, keys: 0 },
    });
    fixture.detectChanges();
    expect(fixture.componentInstance.hasUnsavedChanges()).toBe(true);
    expect(window.dispatchEvent(new Event('beforeunload', { cancelable: true }))).toBe(false);
  });
});
