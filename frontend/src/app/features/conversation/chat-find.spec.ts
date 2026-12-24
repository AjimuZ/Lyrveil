// The find bar of a conversation: what its count says while the answer is on its way, when the search has failed and
// when the matches are here, and what its keys and buttons ask for.
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { ChatFind } from './chat-find';

interface Shown {
  readonly query: string;
  readonly count: number;
  readonly position: number;
  readonly busy: boolean;
  readonly failed: boolean;
}

const EMPTY: Shown = { query: 'mare', count: 0, position: 0, busy: false, failed: false };

describe('ChatFind', () => {
  let fixture: ComponentFixture<ChatFind>;
  const root = (): HTMLElement => fixture.nativeElement as HTMLElement;

  /** Gives the bar the inputs `EMPTY` with `shown` over them, and returns what its count says. */
  function countOf(shown: Partial<Shown>): string {
    for (const [name, value] of Object.entries({ ...EMPTY, ...shown })) {
      fixture.componentRef.setInput(name, value);
    }
    fixture.detectChanges();
    return root().querySelector('[data-testid="find-count"]')?.textContent?.trim() ?? 'no count';
  }

  beforeEach(() => {
    fixture = TestBed.createComponent(ChatFind);
  });

  it('counts the matches, and says there are none only once the search has ended', () => {
    expect(countOf({ query: '  ' })).toBe('');
    expect(countOf({ busy: true })).toBe('Cerco…');
    expect(countOf({ failed: true })).toBe('Ricerca fallita');
    expect(countOf({})).toBe('Nessun risultato');
    expect(countOf({ count: 3, position: 1 })).toBe('1 di 3');
    // The matches are known and the history is still loading back to the current one.
    expect(countOf({ count: 3, position: 1, busy: true })).toBe('Cerco…');
  });

  it('steps with Enter, Shift+Enter and the buttons, which wait for a match', () => {
    const steps: number[] = [];
    fixture.componentInstance.step.subscribe((delta) => steps.push(delta));
    const button = (label: string): HTMLButtonElement =>
      root().querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`) as HTMLButtonElement;

    countOf({});
    expect(button('Risultato precedente').disabled).toBe(true);
    expect(button('Risultato successivo').disabled).toBe(true);

    countOf({ count: 2, position: 2 });
    const field = root().querySelector<HTMLInputElement>('#chat-find-field') as HTMLInputElement;
    field.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', cancelable: true }));
    button('Risultato precedente').click();
    button('Risultato successivo').click();
    expect(steps).toEqual([1, -1, 1]);
  });
});
