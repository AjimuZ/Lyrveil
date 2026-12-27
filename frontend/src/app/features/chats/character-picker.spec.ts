// The choice of the characters of a group: the list and its search, how many fit, equal names, and the chosen ones.
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { find, findAll, textOf } from '../../shared/ui/test-dom';
import { CharacterPicker } from './character-picker';
import { Character } from './chats.model';

function character(id: string, fullName: string, occupation: string | null = null): Character {
  return {
    id,
    first_name: fullName.split(' ')[0] ?? '',
    last_name: null,
    full_name: fullName,
    age: 30,
    grammatical_gender: 'non_indicato',
    primary_language: 'it',
    status: 'active',
    created_at: '2026-12-27T10:00:00.000Z',
    updated_at: '2026-12-27T10:00:00.000Z',
    occupation,
  };
}

const SIX = [
  character('c1', 'Dario Conti', 'Caffettiere'),
  character('c2', 'Chiara'),
  character('c3', 'Enea'),
  character('c4', 'Fabia'),
  character('c5', 'Gino'),
  character('c6', 'Irene'),
];
const SEVEN = [...SIX, character('c7', 'Nicolò Serra', 'Fotografo')];

describe('CharacterPicker (T-GRP-21)', () => {
  let fixture: ComponentFixture<CharacterPicker>;
  let root: HTMLElement;

  async function show(characters: readonly Character[], room = 5, taken: readonly string[] = ['Alba']): Promise<void> {
    fixture = TestBed.createComponent(CharacterPicker);
    const texts = { label: 'newChat.other', hint: 'newChat.otherHint', idPrefix: 'p' };
    const inputs = { value: [], characters, room, taken, ...texts };
    for (const [name, value] of Object.entries(inputs)) {
      fixture.componentRef.setInput(name, value);
    }
    root = fixture.nativeElement as HTMLElement;
    await settle();
  }

  async function settle(): Promise<void> {
    fixture.detectChanges();
    await fixture.whenStable();
  }

  const value = (): readonly string[] => fixture.componentInstance.value();
  const referred = (element: Element, attribute: string): string => {
    const id = element.getAttribute(attribute);
    return id === null ? '' : textOf(find(root, `#${id}`)).trim();
  };
  const boxes = (): HTMLInputElement[] => findAll<HTMLInputElement>(root, 'input[type="checkbox"]');
  const names = (): string[] => boxes().map((box) => referred(box, 'aria-labelledby'));
  const boxOf = (name: string): HTMLInputElement => {
    const box = boxes()[names().indexOf(name)];
    if (box === undefined) {
      throw new Error(`${name} is not in the list`);
    }
    return box;
  };
  const note = (): string => textOf(find(root, '[role="status"]')).trim();
  const press = async (...pressed: string[]): Promise<void> => {
    for (const name of pressed) {
      boxOf(name).click();
      await settle();
    }
  };
  const searchField = (): HTMLInputElement | null => root.querySelector('input[type="search"]');
  const search = async (text: string): Promise<void> => {
    const field = find<HTMLInputElement>(root, 'input[type="search"]');
    field.value = text;
    field.dispatchEvent(new Event('input'));
    await settle();
  };
  const removals = (): (string | null)[] =>
    findAll(root, '.chips button').map((button) => button.getAttribute('aria-label'));

  it('is a group with a title and a hint, whose value follows the order of the choice', async () => {
    await show(SIX);
    const group = find(root, '[role="group"]');
    expect(referred(group, 'aria-labelledby')).toBe('Insieme a');
    expect(referred(group, 'aria-describedby')).toContain('fino a sei in tutto');
    expect(names()).toEqual(['Dario Conti', 'Chiara', 'Enea', 'Fabia', 'Gino', 'Irene']);
    expect(referred(boxOf('Dario Conti'), 'aria-describedby')).toBe('Caffettiere');
    expect(boxOf('Chiara').hasAttribute('aria-describedby')).toBe(false);

    await press('Enea', 'Dario Conti', 'Chiara', 'Enea');
    expect(value()).toEqual(['c1', 'c2']);
    expect(boxes().map((box) => box.checked)).toEqual([true, true, false, false, false, false]);
    // A short list shows who is chosen by itself.
    expect(searchField()).toBeNull();
    expect(removals()).toEqual([]);
  });

  it('searches a long list by name and job without accents, and keeps who is chosen', async () => {
    await show(SEVEN);
    await press('Chiara');
    await search('NICOLO');
    expect(names()).toEqual(['Nicolò Serra']);
    await search('foto');
    expect(names()).toEqual(['Nicolò Serra']);
    await press('Nicolò Serra');
    expect(value()).toEqual(['c2', 'c7']);
    expect(removals()).toEqual(['Togli Chiara', 'Togli Nicolò Serra']);

    await search('zzz');
    expect(names()).toEqual([]);
    expect(note()).toBe('Nessun personaggio corrisponde alla ricerca.');

    // Esc clears the text, and without text it is left to the dialog around.
    const escape = (): boolean => {
      const key = new KeyboardEvent('keydown', { key: 'Escape', cancelable: true });
      return find(root, 'input[type="search"]').dispatchEvent(key);
    };
    expect(escape()).toBe(false);
    await settle();
    expect(names()).toHaveLength(7);
    expect(note()).toBe('');
    expect(escape()).toBe(true);
  });

  it('offers nobody else once the group is full, and lets everybody chosen go', async () => {
    await show(SIX, 2);
    await press('Gino', 'Irene');
    expect(note()).toBe('Il gruppo è al completo.');
    expect(boxes().map((box) => box.disabled)).toEqual([true, true, true, true, false, false]);

    await press('Gino');
    expect(note()).toBe('');
    expect(boxes().some((box) => box.disabled)).toBe(false);
  });

  it('does not offer a name that is in the chat already, and says so', async () => {
    const reason = 'Nella chat c\'è già questo nome';
    await show([character('c1', 'Dario Conti', 'Caffettiere'), character('c2', 'DÀRIO'), character('c3', 'Alba Neri')]);
    expect(boxOf('Alba Neri').disabled).toBe(true);
    expect(referred(boxOf('Alba Neri'), 'aria-describedby')).toBe(reason);
    expect(boxOf('DÀRIO').disabled).toBe(false);

    await press('Dario Conti');
    expect(boxOf('DÀRIO').disabled).toBe(true);
    expect(referred(boxOf('DÀRIO'), 'aria-describedby')).toBe(reason);
    expect(referred(boxOf('Dario Conti'), 'aria-describedby')).toBe('Caffettiere');

    // The name of who is chosen can be taken later, by another persona: it says so, and can still be taken away.
    fixture.componentRef.setInput('taken', ['Dario']);
    await settle();
    expect(boxOf('Dario Conti').disabled).toBe(false);
    expect(referred(boxOf('Dario Conti'), 'aria-describedby')).toBe(reason);
    await press('Dario Conti');
    expect(value()).toEqual([]);
  });

  it('takes a chosen one away under the list, and the focus goes to the next, at last to the search', async () => {
    await show(SEVEN);
    await press('Gino', 'Enea', 'Chiara');
    const remove = async (label: string): Promise<string | null | undefined> => {
      find(root, `button[aria-label="${label}"]`).click();
      await settle();
      return document.activeElement?.getAttribute('aria-label');
    };
    expect(await remove('Togli Enea')).toBe('Togli Chiara');
    expect(value()).toEqual(['c5', 'c2']);
    expect(await remove('Togli Chiara')).toBe('Togli Gino');
    expect(await remove('Togli Gino')).toBe('Cerca tra i personaggi');
    expect(value()).toEqual([]);
    expect(boxes().some((box) => box.checked)).toBe(false);
  });
});
