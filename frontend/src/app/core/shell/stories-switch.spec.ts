import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { StoriesScreen, StoriesSwitch } from './stories-switch';

describe('StoriesSwitch', () => {
  let fixture: ComponentFixture<StoriesSwitch>;

  function render(current: StoriesScreen): HTMLElement {
    TestBed.configureTestingModule({ providers: [provideRouter([])] });
    fixture = TestBed.createComponent(StoriesSwitch);
    fixture.componentRef.setInput('current', current);
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  afterEach(() => fixture.destroy());

  it('is a navigation named Storie with the two real destinations, the current one marked', () => {
    const root = render('worlds');
    expect(root.querySelector('nav')?.getAttribute('aria-label')).toBe('Storie');
    const links = [...root.querySelectorAll('a')];
    expect(links.map((link) => [link.textContent?.trim(), link.getAttribute('href')])).toEqual([
      ['Scenari', '/scenarios'],
      ['Mondi', '/worlds'],
    ]);
    expect(links.map((link) => link.getAttribute('aria-current'))).toEqual([null, 'page']);
  });

  it('shows only on phones, through the global ob-only-phone class on its host', () => {
    const root = render('scenarios');
    expect(root.classList).toContain('ob-only-phone');
    expect(root.querySelector('a[aria-current="page"]')?.getAttribute('href')).toBe('/scenarios');
  });
});
