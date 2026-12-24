import { ComponentFixture, TestBed } from '@angular/core/testing';

import { MemoryDetail, Proposal, ProposalChange, ProposalField } from './memory.model';
import { ProposalForm } from './proposal-form';

const MEMORY: MemoryDetail = {
  id: 'p1',
  character_id: 'c1',
  scope: 'conversation',
  conversation_id: 'chat1',
  kind: 'identity_candidate',
  content: 'Bruno porta la barba.',
  subject_key: 'character.appearance',
  value_text: 'barba',
  provenance: 'stated',
  durability: 'lasting',
  status: 'active',
  importance: 3,
  confidence: 0.95,
  locked: false,
  needs_review: false,
  expires_at: null,
  conflict_group_id: null,
  version: 1,
  updated_at: '2026-11-07T10:00:00.000Z',
  source_count: 0,
  sources: [],
  conflict: [],
};
const BEARD: Proposal = { memory: MEMORY, field: 'visual.face', value: 'barba', photo_tag: 'beard' };

/** The fields of the card, with `face` as the text of the face. */
function fieldsWith(face: string, locked = false): readonly ProposalField[] {
  return [
    { path: 'identity.first_name', mode: 'replace', current: 'Bruno', locked: false },
    { path: 'identity.setting', mode: 'replace', current: '', locked: false },
    { path: 'traits', mode: 'add', current: null, locked: false },
    { path: 'visual.hair', mode: 'append', current: 'Capelli neri.', locked: true },
    { path: 'visual.face', mode: 'append', current: face, locked },
  ];
}

describe('ProposalForm', () => {
  let fixture: ComponentFixture<ProposalForm>;
  let root: HTMLElement;
  let applied: ProposalChange[];

  beforeEach(() => {
    fixture = TestBed.createComponent(ProposalForm);
    root = fixture.nativeElement as HTMLElement;
    applied = [];
    fixture.componentInstance.applied.subscribe((change) => applied.push(change));
  });

  function show(proposal: Proposal, fields = fieldsWith('Viso spigoloso.')): void {
    fixture.componentRef.setInput('proposal', proposal);
    fixture.componentRef.setInput('fields', fields);
    fixture.detectChanges();
  }

  const select = (): HTMLSelectElement => root.querySelector('select') as HTMLSelectElement;
  const box = (): HTMLInputElement => root.querySelector('#proposal-value-p1') as HTMLInputElement;
  const photos = (): HTMLInputElement | null => root.querySelector('input[type="checkbox"]');
  const button = (): HTMLButtonElement => root.querySelector('button') as HTMLButtonElement;

  function choose(path: string): void {
    select().value = path;
    select().dispatchEvent(new Event('change', { bubbles: true }));
    fixture.detectChanges();
  }

  function write(text: string): void {
    box().value = text;
    box().dispatchEvent(new Event('input', { bubbles: true }));
    fixture.detectChanges();
  }

  it('starts from the suggested field, with the text of the card before the new one, and the photo tag on', () => {
    show(BEARD);
    expect(select().value).toBe('visual.face');
    expect(box().value).toBe('Viso spigoloso. Barba');
    expect(root.textContent).toContain('Ora: Viso spigoloso.');
    expect(root.querySelector(`#${String(box().getAttribute('aria-describedby'))}`)?.textContent).toContain(
      'togli ciò che non vale più',
    );
    expect(root.textContent).toContain('Usa anche nelle foto (beard)');
    expect(photos()?.checked).toBe(true);

    write('Viso spigoloso, con la barba. ');
    button().click();
    expect(applied).toEqual([
      { field: 'visual.face', value: 'Viso spigoloso, con la barba.', photo_tag: 'beard', current: 'Viso spigoloso.' },
    ]);
  });

  it('leaves the photo tag out when the user turns it off', () => {
    show(BEARD, fieldsWith(''));
    expect(box().value).toBe('barba');
    expect(root.textContent).toContain('Ora è vuoto.');
    expect(root.textContent).not.toContain('togli ciò che non vale più');
    photos()?.click();
    fixture.detectChanges();
    button().click();
    expect(applied).toEqual([{ field: 'visual.face', value: 'barba', photo_tag: null, current: '' }]);
  });

  it('fills the text again for the field the user chooses, without the tag of the suggested one', () => {
    show(BEARD);
    write('Testo mio');
    choose('identity.setting');
    expect(box().value).toBe('barba');
    expect(photos()).toBeNull();

    choose('traits');
    expect(box().value).toBe('Bruno porta la barba.');
    expect(root.textContent).toContain('Si aggiunge ai tratti che il personaggio ha già.');
    button().click();
    expect(applied).toEqual([{ field: 'traits', value: 'Bruno porta la barba.', photo_tag: null, current: null }]);
  });

  it('cannot be applied without a field or a text', () => {
    show({ ...BEARD, field: null, value: 'barba', photo_tag: null });
    expect(select().value).toBe('');
    expect(root.querySelector('#proposal-value-p1')).toBeNull();
    expect(button().disabled).toBe(true);

    choose('identity.setting');
    expect(button().disabled).toBe(false);
    write('  ');
    expect(button().disabled).toBe(true);
    root.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
    expect(applied).toEqual([]);
  });

  it('offers no locked field, and says why a suggested one cannot be applied', () => {
    show(BEARD, fieldsWith('Viso spigoloso.', true));
    const locked = [...select().options].filter((option) => option.disabled).map((option) => option.textContent?.trim());
    expect(locked).toEqual(['Capelli (bloccato)', 'Viso (bloccato)']);
    expect(root.textContent).toContain('Questo campo è bloccato: sbloccalo nella scheda.');
    expect(button().disabled).toBe(true);
  });

  it('keeps what the user typed when the list is read again, until the card says something else', () => {
    show(BEARD);
    write('Testo mio');
    show({ ...BEARD }, fieldsWith('Viso spigoloso.'));
    expect(box().value).toBe('Testo mio');

    show({ ...BEARD }, fieldsWith('Viso ovale'));
    expect(box().value).toBe('Viso ovale. Barba');
    expect(root.textContent).toContain('Ora: Viso ovale');
  });
});
