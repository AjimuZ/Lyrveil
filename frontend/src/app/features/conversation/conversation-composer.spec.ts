// The composer's counter pill: empty (and so hidden by :empty) below 7000 characters, the count from 7000, the refusal
// over 8000.
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { ConversationComposer, COUNTER_FROM } from './conversation-composer';
import { MAX_MESSAGE_CHARS } from './conversation.model';

describe('ConversationComposer', () => {
  function setup(draft: string): { fixture: ComponentFixture<ConversationComposer>; counter: HTMLElement } {
    const fixture = TestBed.createComponent(ConversationComposer);
    fixture.componentRef.setInput('draft', draft);
    fixture.detectChanges();
    const counter = (fixture.nativeElement as HTMLElement).querySelector<HTMLElement>('#composer-count');
    if (counter === null) {
      throw new Error('no #composer-count');
    }
    return { fixture, counter };
  }

  it('leaves the counter truly empty below the threshold, so the pill stays hidden', () => {
    const { counter } = setup('Ciao');
    expect(counter.textContent).toBe('');
    expect(counter.matches(':empty')).toBe(true);
    expect(getComputedStyle(counter).display).toBe('none');
  });

  it('counts from the threshold and refuses over the limit', () => {
    const { fixture, counter } = setup('a'.repeat(COUNTER_FROM));
    expect(counter.textContent).toBe(`${(7000).toLocaleString('it-IT')} / ${(8000).toLocaleString('it-IT')}`);
    expect(counter.classList.contains('over')).toBe(false);

    fixture.componentRef.setInput('draft', 'a'.repeat(MAX_MESSAGE_CHARS + 1));
    fixture.detectChanges();
    expect(counter.textContent).toContain('supera il limite');
    expect(counter.classList.contains('over')).toBe(true);
  });
});
