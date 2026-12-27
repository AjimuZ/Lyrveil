// T-CHR-30, the page of a character that was written from the card of another application says what became of its
// scenario and its lore.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { Character } from '../chats/chats.model';
import { AiCardExtras } from './ai-card-extras';
import { AiCardSaved } from './ai-card-saved';
import { AiCardOrigin } from './ai-card.model';

const MIA = { id: 'c1', first_name: 'Mia', primary_language: 'it' } as unknown as Character;
const ORIGIN = {
  name: 'Mia Rossi',
  first_name: 'Mia',
  opening: { title: 'Di notte', description: '', setting: '', opening_message: 'Ci sei?' },
  saveOpening: true,
  file: new File(['card'], 'mia.png'),
  loreEntries: 3,
  addLore: true,
} as unknown as AiCardOrigin;

describe('AiCardSaved (T-CHR-30)', () => {
  let backend: HttpTestingController;
  let extras: AiCardExtras;
  let fixture: ComponentFixture<AiCardSaved>;
  let root: HTMLElement;

  async function settle(): Promise<void> {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
    fixture.detectChanges();
  }
  const said = (): string => root.textContent?.replace(/\s+/g, ' ').trim() ?? '';
  const links = (): (string | null)[] => [...root.querySelectorAll('a')].map((link) => link.getAttribute('href'));

  beforeEach(async () => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting(), provideRouter([])] });
    backend = TestBed.inject(HttpTestingController);
    extras = TestBed.inject(AiCardExtras);
    fixture = TestBed.createComponent(AiCardSaved);
    fixture.componentRef.setInput('characterId', 'c1');
    root = fixture.nativeElement as HTMLElement;
    await settle();
  });

  afterEach(() => backend.verify());

  it('follows the work and leads to what was saved', async () => {
    expect(said()).toBe('');
    void extras.keep(MIA, ORIGIN);
    await settle();
    expect(said()).toContain('Salvo lo scenario…');
    expect(said()).toContain('Aggiungo le voci di lore della card.');
    backend.expectOne('/api/v1/scenarios').flush({ id: 's1' });
    await settle();
    backend
      .expectOne('/api/v1/characters/c1/lore/import')
      .flush({ book: {}, report: { entries: 3, disabled: 1, left_out: 0 } });
    await settle();
    expect(said()).toContain('Ho salvato anche lo scenario.');
    expect(said()).toContain('Ho aggiunto 3 voci di lore della card. Una è disattivata');
    expect(links()).toEqual(['/scenarios', '/characters/c1/lore']);
    expect(root.querySelector('button')).toBeNull();

    fixture.destroy();
    expect(extras.current()).toBeNull();
  });

  it('says why something was not saved, and tries again when asked', async () => {
    void extras.keep(MIA, { ...ORIGIN, addLore: false });
    const detail = 'Il titolo parla di un minorenne.';
    backend
      .expectOne('/api/v1/scenarios')
      .flush({ code: 'CONTENT_POLICY_BLOCKED', detail }, { status: 422, statusText: 'Unprocessable Content' });
    await settle();
    expect(said()).toContain(`Lo scenario non è stato salvato. ${detail}`);
    root.querySelector('button')?.focus();
    root.querySelector('button')?.click();
    await settle();
    expect(root.querySelector('button')).toBeNull();
    expect(document.activeElement).toBe(root.querySelector('[role="status"]'));
    backend.expectOne('/api/v1/scenarios').flush({ id: 's1' });
    await settle();
    expect(said()).toContain('Ho salvato anche lo scenario.');
  });

  it('says nothing on the page of another character', async () => {
    void extras.keep({ ...MIA, id: 'c2' }, { ...ORIGIN, addLore: false });
    await settle();
    expect(said()).toBe('');
    fixture.destroy();
    expect(extras.current()?.character.id).toBe('c2');
    backend.expectOne('/api/v1/scenarios').flush({ id: 's1' });
  });
});
