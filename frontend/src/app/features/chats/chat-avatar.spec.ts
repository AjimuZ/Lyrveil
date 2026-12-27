// The picture of a chat: one face, the first two of a group, and how many more it has.
import { TestBed } from '@angular/core/testing';

import { ChatAvatar } from './chat-avatar';
import { Conversation } from './chats.model';

const NAMES = ['Alba', 'Dario', 'Chiara', 'Enea', 'Fabia', 'Gino'];

/** Draws the picture of a chat with the first `count` of NAMES. */
function draw(count: number): HTMLElement {
  const members = NAMES.slice(0, count).map((name, place) => ({
    character_id: `c${place}`,
    first_name: name,
    name,
    avatar_url: null,
    place,
  }));
  const fixture = TestBed.createComponent(ChatAvatar);
  fixture.componentRef.setInput('chat', { character_name: 'Alba', members } as Partial<Conversation>);
  fixture.componentRef.setInput('name', 'Alba');
  fixture.componentRef.setInput('size', 60);
  fixture.detectChanges();
  return fixture.nativeElement as HTMLElement;
}

describe('ChatAvatar (T-GRP-21)', () => {
  it('draws two faces at most, and counts the other characters of a group', () => {
    const drawn = [1, 2, 3, 6].map((count) => {
      const root = draw(count);
      const faces = Array.from(root.querySelectorAll('ob-avatar'), (face) => face.textContent?.trim());
      return [faces.join(''), root.querySelector('.more')?.textContent ?? null];
    });
    expect(drawn).toEqual([
      ['A', null],
      ['AD', null],
      ['AD', '+1'],
      ['AD', '+4'],
    ]);
  });

  it('keeps the number from assistive technology, which reads the names beside it', () => {
    expect(draw(3).querySelector('.more')?.getAttribute('aria-hidden')).toBe('true');
  });
});
