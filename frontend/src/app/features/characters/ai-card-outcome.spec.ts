// T-CHR-30, what is said above the form of a character written from the card of another application, and what the user
// can keep of that card.
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { AiCardOutcome } from './ai-card-outcome';
import { AiCardStart } from './ai-card-start';
import { AiCardOrigin } from './ai-card.model';

const ORIGIN: AiCardOrigin = {
  name: 'Mia Rossi',
  sameName: true,
  shortened: false,
  pictureLeft: null,
  opening: null,
  saveOpening: true,
  file: new File(['x'], 'mia.png', { type: 'image/png' }),
  loreEntries: 0,
  addLore: false,
};
const OPENING = {
  title: 'Il turno di notte',
  description: 'Mia scrive durante la pausa.',
  setting: '',
  opening_message: 'Sei ancora sveglio?',
};

describe('AiCardOutcome (T-CHR-30)', () => {
  let fixture: ComponentFixture<AiCardOutcome>;
  let start: AiCardStart;
  let root: HTMLElement;

  async function show(origin: Partial<AiCardOrigin> | null): Promise<string> {
    start.setOrigin(origin && { ...ORIGIN, ...origin });
    await fixture.whenStable();
    fixture.detectChanges();
    return words(root);
  }
  const words = (element: Element | null | undefined): string => element?.textContent?.replace(/\s+/g, ' ').trim() ?? '';
  const boxes = (): HTMLInputElement[] => [...root.querySelectorAll<HTMLInputElement>('input[type="checkbox"]')];
  const labels = (): string[] => boxes().map((box) => words(box.closest('label')));

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [AiCardStart, provideApi()] });
    start = TestBed.inject(AiCardStart);
    fixture = TestBed.createComponent(AiCardOutcome);
    root = fixture.nativeElement as HTMLElement;
  });

  it('says nothing of a character without a card, or of a card that left nothing to say', async () => {
    expect(await show(null)).toBe('');
    expect(await show({})).toBe('');
  });

  it('says what the character did not get of its card, and why', async () => {
    expect(await show({ shortened: true })).toContain('il modello ne ha letto solo la prima parte');

    const other = 'Il personaggio non ha lo stesso nome della card (Mia Rossi).';
    const picture = "L'immagine della card mostrerebbe qualcun altro, quindi disegno un ritratto.";
    const lore = 'Le voci di lore della card parlano di qualcun altro, quindi non si possono aggiungere.';
    expect(await show({ sameName: false })).toBe('');
    expect(await show({ sameName: false, pictureLeft: 'otherName' })).toBe(`${other} ${picture}`);
    expect(await show({ sameName: false, loreEntries: 2 })).toBe(`${other} ${lore}`);
    expect(boxes()).toEqual([]);
    expect(await show({ sameName: false, pictureLeft: 'otherName', loreEntries: 2 })).toBe(
      `${other} ${picture} ${lore}`,
    );

    const lost = await show({ pictureLeft: 'gone', loreEntries: 2, file: null });
    expect(lost).toContain("L'immagine della card non c'è più");
    expect(lost).toContain('Le voci di lore della card non ci sono più');
    expect(boxes()).toEqual([]);
  });

  it('shows how the chat can begin, to save as a scenario unless the user says no', async () => {
    const said = await show({ sameName: false, opening: OPENING });
    expect(words(root.querySelector('h2'))).toBe('Come può iniziare la chat');
    expect(said).toContain('Mia scrive durante la pausa.');
    expect(words(root.querySelector('blockquote'))).toBe('Sei ancora sveglio?');
    expect(labels()).toEqual(['Salva anche lo scenario «Il turno di notte»']);
    expect(boxes()[0]?.checked).toBe(true);
    boxes()[0]?.click();
    expect(start.origin()?.saveOpening).toBe(false);
  });

  it('offers the lore of the card, off until the user wants it', async () => {
    await show({ loreEntries: 1 });
    expect(labels()).toEqual(['Aggiungi anche la voce di lore della card']);
    await show({ loreEntries: 12 });
    expect(labels()).toEqual(['Aggiungi anche le 12 voci di lore della card']);
    const box = boxes()[0];
    expect(box?.checked).toBe(false);
    const hint = root.querySelector(`#${box?.getAttribute('aria-describedby')}`);
    expect(words(hint)).toContain('Restano nella lingua della card');
    box?.click();
    expect(start.origin()?.addLore).toBe(true);
  });
});
