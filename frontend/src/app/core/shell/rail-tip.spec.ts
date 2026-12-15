import { Component } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { RAIL_TIP_GAP, RailTip } from './rail-tip';

@Component({
  imports: [RailTip],
  template: `<a href="/chats" lyrRailTip><span class="label">Chat</span></a><button type="button">Altro</button>`,
})
class Host {}

describe('RailTip', () => {
  let fixture: ComponentFixture<Host>;
  let link: HTMLAnchorElement;

  const escape = (): void => {
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    fixture.detectChanges();
  };
  const fire = (type: string): void => {
    link.dispatchEvent(new Event(type, { bubbles: type === 'focusin' || type === 'focusout' }));
    fixture.detectChanges();
  };

  beforeEach(() => {
    fixture = TestBed.createComponent(Host);
    fixture.detectChanges();
    const found = (fixture.nativeElement as HTMLElement).querySelector('a');
    if (found === null) {
      throw new Error('the host renders no link');
    }
    link = found;
    link.getBoundingClientRect = () => ({ top: 100, right: 60, bottom: 148, left: 12, width: 48, height: 48 }) as DOMRect;
  });

  it('places the tooltip beside the control on pointer entry and on focus', () => {
    fire('pointerenter');
    expect(link.style.getPropertyValue('--tip-x')).toBe(`${60 + RAIL_TIP_GAP}px`);
    expect(link.style.getPropertyValue('--tip-y')).toBe('124px');

    link.style.removeProperty('--tip-x');
    fire('focusin');
    expect(link.style.getPropertyValue('--tip-x')).toBe(`${60 + RAIL_TIP_GAP}px`);
  });

  it('lets Escape hide the tooltip of a hovered control until the pointer leaves (WCAG 1.4.13)', () => {
    escape();
    expect(link.hasAttribute('data-tip-off')).toBe(false);

    fire('pointerenter');
    escape();
    expect(link.hasAttribute('data-tip-off')).toBe(true);

    fire('pointerleave');
    expect(link.hasAttribute('data-tip-off')).toBe(false);
  });

  it('keeps the tooltip hidden while the focus or the pointer is still on the control', () => {
    fire('focusin');
    fire('pointerenter');
    escape();
    expect(link.hasAttribute('data-tip-off')).toBe(true);

    fire('pointerleave');
    expect(link.hasAttribute('data-tip-off')).toBe(true);

    fire('focusout');
    expect(link.hasAttribute('data-tip-off')).toBe(false);
  });

  it('places a shown tooltip again when a container scrolls, and stops once the control is left', () => {
    const scroller = document.createElement('div');
    document.body.append(scroller);
    fire('pointerenter');
    link.getBoundingClientRect = () => ({ top: 40, right: 60, bottom: 88, left: 12, width: 48, height: 48 }) as DOMRect;
    scroller.dispatchEvent(new Event('scroll'));
    expect(link.style.getPropertyValue('--tip-y')).toBe('64px');

    fire('pointerleave');
    link.getBoundingClientRect = () => ({ top: 0, right: 60, bottom: 48, left: 12, width: 48, height: 48 }) as DOMRect;
    scroller.dispatchEvent(new Event('scroll'));
    expect(link.style.getPropertyValue('--tip-y')).toBe('64px');
    scroller.remove();
  });
});
