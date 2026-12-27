// T-CHR-30, what is said above the form of a character written from the card of another application, and what the user
// can keep of that card.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { AiCardOutcome } from './ai-card-outcome';
import { AiCardStart } from './ai-card-start';
import { AiCardOrigin } from './ai-card.model';

const ORIGIN: AiCardOrigin = {
  name: 'Mia Rossi',
  first_name: 'Mia',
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
  description: '{{char}} scrive durante la pausa.',
  setting: '',
  opening_message: 'Sei ancora sveglio?',
};

describe('AiCardOutcome (T-CHR-30)', () => {
  let fixture: ComponentFixture<AiCardOutcome>;
  let backend: HttpTestingController;
  let start: AiCardStart;
  let root: HTMLElement;

  /** Shows `origin` above the form of a character called `firstName`. */
  async function show(origin: Partial<AiCardOrigin> | null, firstName = 'Mia'): Promise<string> {
    start.setOrigin(origin && { ...ORIGIN, ...origin });
    return call(firstName);
  }
  /** Writes `firstName` in the form. */
  async function call(firstName: string): Promise<string> {
    fixture.componentRef.setInput('firstName', firstName);
    await fixture.whenStable();
    fixture.detectChanges();
    return words(root);
  }
  const words = (element: Element | null | undefined): string => element?.textContent?.replace(/\s+/g, ' ').trim() ?? '';
  const boxes = (): HTMLInputElement[] => [...root.querySelectorAll<HTMLInputElement>('input[type="checkbox"]')];
  const labels = (): string[] => boxes().map((box) => words(box.closest('label')));

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [AiCardStart, provideApi(), provideHttpClientTesting()] });
    backend = TestBed.inject(HttpTestingController);
    start = TestBed.inject(AiCardStart);
    fixture = TestBed.createComponent(AiCardOutcome);
    fixture.componentRef.setInput('firstName', 'Mia');
    root = fixture.nativeElement as HTMLElement;
  });

  afterEach(() => backend.verify());

  it('says nothing of a character without a card, or of a card that left nothing to say', async () => {
    expect(await show(null)).toBe('');
    expect(await show({})).toBe('');
  });

  it('says what the character did not get of its card, and why', async () => {
    expect(await show({ shortened: true })).toContain('il modello ne ha letto solo la prima parte');

    const other = 'Il personaggio non ha lo stesso nome della card (Mia Rossi).';
    const picture = "L'immagine della card mostrerebbe qualcun altro, quindi disegno un ritratto.";
    const lore = 'Le voci di lore della card parlano di qualcun altro, quindi non si possono aggiungere.';
    expect(await show({}, 'Sofia')).toBe('');
    expect(await show({ pictureLeft: 'otherName' }, 'Sofia')).toBe(`${other} ${picture}`);
    expect(await show({ loreEntries: 2 }, 'Sofia')).toBe(`${other} ${lore}`);
    expect(boxes()).toEqual([]);
    expect(await show({ pictureLeft: 'otherName', loreEntries: 2 }, 'Sofia')).toBe(`${other} ${picture} ${lore}`);

    const lost = await show({ pictureLeft: 'gone', loreEntries: 2, file: null });
    expect(lost).toContain("L'immagine della card non c'è più");
    expect(lost).toContain('Le voci di lore della card non ci sono più');
    expect(boxes()).toEqual([]);
  });

  it('shows how the chat can begin, to save as a scenario unless the user says no', async () => {
    const said = await show({ opening: OPENING });
    expect(words(root.querySelector('h2'))).toBe('Come può iniziare la chat');
    expect(said).toContain('Mia scrive durante la pausa.');
    expect(words(root.querySelector('blockquote'))).toBe('Sei ancora sveglio?');
    expect(labels()).toEqual(['Salva anche lo scenario «Il turno di notte»']);
    expect(boxes()[0]?.checked).toBe(true);
    boxes()[0]?.click();
    expect(start.origin()?.saveOpening).toBe(false);
  });

  it('follows the name in the form', async () => {
    await show({ opening: { ...OPENING, title: 'Una sera da {{char}}' }, loreEntries: 1, addLore: true });
    const lore = 'Aggiungi anche la voce di lore della card';
    expect(labels()).toEqual(['Salva anche lo scenario «Una sera da Mia»', lore]);

    const said = await call('Luca');
    expect(said).toContain('Luca scrive durante la pausa.');
    expect(said).toContain('Il personaggio non ha lo stesso nome della card (Mia Rossi). Le voci di lore');
    expect(said).not.toContain('disegno un ritratto');
    expect(labels()).toEqual(['Salva anche lo scenario «Una sera da Luca»']);

    // An empty field is not another name yet.
    expect(await call(' ')).toContain('… scrive durante la pausa.');
    expect(labels()).toEqual(['Salva anche lo scenario «Una sera da …»', lore]);
    await call('Mia');
    expect(boxes().map((box) => box.checked)).toEqual([true, true]);
  });

  it('shows the name that a new chat gives the user, and never a placeholder', async () => {
    const texts = { description: '{{char}} e {{user}} si scrivono.', opening_message: 'Ciao {{ User }}!' };
    const opening = { ...OPENING, ...texts };
    const said = (): readonly string[] => ['section > p', 'blockquote'].map((part) => words(root.querySelector(part)));
    await show({ opening });
    expect(said()).toEqual(['Mia e Tu si scrivono.', 'Ciao Tu!']);
    const items = [{ name: 'Anna', is_default: true }, { name: 'Marco' }];
    backend.expectOne('/api/v1/personas?status=active').flush({ items });
    await new Promise((resolve) => setTimeout(resolve));
    await call('Mia');
    expect(said()).toEqual(['Mia e Anna si scrivono.', 'Ciao Anna!']);
    // The name is read once.
    await show({ opening }, 'Luca');
    expect(said()).toEqual(['Luca e Anna si scrivono.', 'Ciao Anna!']);
  });

  it('calls the user with the word of the app when the name cannot be read', async () => {
    await show({ opening: { ...OPENING, opening_message: 'Ciao {{user}}!' } });
    backend.expectOne('/api/v1/personas?status=active').error(new ProgressEvent('error'));
    await new Promise((resolve) => setTimeout(resolve));
    await call('Mia');
    expect(words(root.querySelector('blockquote'))).toBe('Ciao Tu!');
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
