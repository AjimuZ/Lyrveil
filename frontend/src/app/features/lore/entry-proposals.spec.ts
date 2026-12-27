// The proposed entries: what is shown of them, how they are corrected and where a refusal goes (T-LOR-16).
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { ApiError } from '../../core/api/api-error';
import { EntryProposals, PROBLEM } from './entry-proposals';
import { LORE_LIMITS, ProposedEntry } from './lore.model';

const ENTRIES: readonly ProposedEntry[] = [
  { id: 0, title: 'Il porto', content: 'Il porto dorme sotto la nebbia.', keys: 'porto, moli' },
  { id: 1, title: 'Il faro', content: 'La luce del faro è spenta.', keys: 'faro' },
  { id: 2, title: 'Le campane', content: 'Suonano quando la nebbia si alza.', keys: 'campane' },
];

describe('EntryProposals', () => {
  let fixture: ComponentFixture<EntryProposals>;
  let root: HTMLElement;

  const entries = (): readonly ProposedEntry[] => fixture.componentInstance.entries();
  const cards = (): HTMLElement[] => [...root.querySelectorAll<HTMLElement>('[data-testid="proposed-entry"]')];
  const named = (label: string): HTMLButtonElement | undefined =>
    [...root.querySelectorAll('button')].find((item) => (item.getAttribute('aria-label') ?? item.textContent?.trim()) === label);
  const problem = (): HTMLElement | null => root.querySelector<HTMLElement>(PROBLEM);
  const title = (): string | undefined => root.querySelector('#proposals-title')?.textContent?.trim();

  function show(inputs: Record<string, unknown>): void {
    for (const [name, value] of Object.entries(inputs)) {
      fixture.componentRef.setInput(name, value);
    }
    fixture.detectChanges();
  }

  function press(label: string): void {
    named(label)?.click();
    fixture.detectChanges();
  }

  function type(id: string, value: string): void {
    const control = root.querySelector<HTMLInputElement | HTMLTextAreaElement>(`#${id}`);
    if (control === null) {
      throw new Error(`no field ${id}`);
    }
    control.value = value;
    control.dispatchEvent(new Event('input', { bubbles: true }));
    fixture.detectChanges();
  }

  /** The refusal of the entry `number`, as the server words it. */
  const refusal = (number: number, detail: string): ApiError => new ApiError('VALIDATION_ERROR', 422, `Voce ${number}: ${detail}`);

  beforeEach(() => {
    fixture = TestBed.createComponent(EntryProposals);
    root = fixture.nativeElement as HTMLElement;
    show({
      entries: ENTRIES,
      leftOut: { blocked: 1, repeated: 0, unusable: 1, keys: 1 },
      attempted: false,
      busy: false,
      error: null,
    });
  });

  it('shows every entry in fields of its own, says how many were left out and takes the corrections', () => {
    expect(title()).toBe('3 voci proposte, non ancora salvate. Controllale e correggile.');
    expect(root.textContent).toContain('2 voci sono state scartate');
    expect(root.textContent).toContain('1 parola chiave è stata scartata');
    expect(cards()).toHaveLength(3);
    expect(root.querySelector<HTMLInputElement>('#proposal-0-keys')?.value).toBe('porto, moli');
    for (const control of root.querySelectorAll('input, textarea')) {
      expect(root.querySelector(`label[for="${control.id}"]`), control.id).not.toBeNull();
    }

    type('proposal-1-content', 'La luce del faro è accesa.');
    type('proposal-1-keys', 'faro, lanterna');
    expect(entries()[1]).toEqual({ id: 1, title: 'Il faro', content: 'La luce del faro è accesa.', keys: 'faro, lanterna' });
    expect(entries()[0]).toBe(ENTRIES[0]);

    show({ leftOut: { blocked: 0, repeated: 0, unusable: 0, keys: 0 } });
    expect(root.textContent).not.toContain('scartat');
  });

  it('removes and adds entries, and keeps the focus near', () => {
    press('Togli la voce 2');
    expect(entries().map((entry) => entry.id)).toEqual([0, 2]);
    expect(document.activeElement).toBe(named('Togli la voce 2'));
    press('Togli la voce 2');
    expect(document.activeElement).toBe(named('Togli la voce 1'));
    press('Togli la voce 1');
    expect(title()).toBe('Nessuna voce rimasta: aggiungine una o scarta la proposta.');
    expect(document.activeElement?.id).toBe('proposals-title');

    press('Aggiungi una voce');
    expect(entries()).toEqual([{ id: -1, title: '', content: '', keys: '' }]);
    expect(document.activeElement?.id).toBe('proposal--1-title');
    // Without a keyword the entry says when it is read.
    expect(root.querySelector('#proposal--1-keys-hint')).not.toBeNull();
    type('proposal--1-keys', 'faro');
    expect(root.querySelector('#proposal--1-keys-hint')).toBeNull();
    expect(root.querySelector('#proposal--1-keys')?.hasAttribute('aria-describedby')).toBe(false);
  });

  it('lets nothing be changed while a save runs', () => {
    const open = (): number => root.querySelectorAll(':is(input, textarea, button):not(:disabled)').length;
    show({ busy: true });
    expect(open()).toBe(0);
    show({ busy: false });
    expect(open()).toBe(root.querySelectorAll('input, textarea, button').length);
  });

  it('takes no more entries than one save does', () => {
    const many = Array.from({ length: LORE_LIMITS.entriesPerSave }, (_, id) => ({ id, title: '', content: 'Nebbia.', keys: 'nebbia' }));
    show({ entries: many });
    expect(named('Aggiungi una voce')).toBeUndefined();
  });

  it('says what is wrong next to its field once a save was tried', () => {
    type('proposal-1-content', '  ');
    type('proposal-2-keys', 'x'.repeat(61));
    expect(root.querySelector('[aria-invalid="true"]')).toBeNull();

    show({ attempted: true });
    expect(root.querySelector('#proposal-1-content-error')?.textContent).toBe('Il contenuto non può essere vuoto.');
    expect(root.querySelector('#proposal-2-keys-error')?.textContent).toBe('Ogni parola può avere al massimo 60 caratteri.');
    expect(root.querySelectorAll('[aria-invalid="true"]')).toHaveLength(2);
    expect(problem()?.id).toBe('proposal-1-content');
  });

  it('keeps a refusal of the server on the entry that it numbers, also when others go', () => {
    show({ attempted: true, error: refusal(2, 'Il campo «contenuto» descrive un minore o un contenuto che l\'app non consente.') });
    expect(root.querySelector('#proposal-1-content-error')?.textContent).toContain('«contenuto»');
    press('Togli la voce 1');
    expect(root.querySelector('#proposal-1-content-error')?.textContent).toContain('«contenuto»');
    press('Togli la voce 1');
    expect(root.querySelector('[aria-invalid="true"]')).toBeNull();

    // A refusal that names no field stands above the fields of its entry. `setInput` ignores the array that it was given
    // last, also when the component has changed its entries since, so the three come back in a new one.
    show({ entries: [...ENTRIES], error: refusal(3, 'Qualcosa non va.') });
    expect(cards()).toHaveLength(3);
    const alert = cards()[2]?.querySelector('[role="alert"]');
    expect(alert?.textContent).toBe('Qualcosa non va.');
    expect(problem()).toBe(alert);
  });

  it('does not show the refusal of an entry that was removed on the next one that is added', () => {
    show({ attempted: true, error: refusal(3, 'Qualcosa non va.') });
    press('Togli la voce 3');
    press('Aggiungi una voce');
    expect(cards()[2]?.querySelector('[role="alert"]')).toBeNull();

    // The same holds for an entry that the user had added.
    show({ entries: [...entries()], error: refusal(3, 'Qualcosa non va.') });
    expect(cards()[2]?.querySelector('[role="alert"]')).not.toBeNull();
    press('Togli la voce 3');
    press('Aggiungi una voce');
    expect(cards()[2]?.querySelector('[role="alert"]')).toBeNull();
  });

  it('keeps the reason at the keywords while the refused one is corrected', () => {
    show({ attempted: true, error: refusal(1, 'La parola chiave «moli» non ha parole utili.') });
    expect(root.querySelector('#proposal-0-keys-error')?.textContent).toContain('«moli»');
    type('proposal-0-keys', 'porto, mol');
    expect(root.querySelector('#proposal-0-keys-error')?.textContent).toContain('«moli»');
    expect(root.querySelector('#proposal-0-keys')?.getAttribute('aria-invalid')).toBe('true');
    expect(root.querySelector('[role="alert"]')).toBeNull();
  });
});
