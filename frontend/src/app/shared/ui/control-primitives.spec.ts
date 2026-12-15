// Behavior of the control primitives: the tabs. Buttons, fields and menus are global classes (styles/components).
import { Component, signal } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { find, findAll, nth, textOf } from './test-dom';
import { ObTabs, TabItem, tabAfterKey } from './tabs';

const root = (fixture: ComponentFixture<unknown>): HTMLElement => fixture.nativeElement as HTMLElement;

const TABS: readonly TabItem[] = [
  { id: 'profile', label: 'Profilo' },
  { id: 'memory', label: 'Ricordi' },
  { id: 'scene', label: 'Scenario' },
];

@Component({
  selector: 'lyr-tabs-host',
  imports: [ObTabs],
  template: `
    <ob-tabs [tabs]="tabs()" label="Sezioni" [(selected)]="selected"><p>{{ selected() }}</p></ob-tabs>
  `,
})
class TabsHost {
  readonly tabs = signal<readonly TabItem[]>(TABS);
  readonly selected = signal('profile');
}

describe('ob-tabs', () => {
  it('moves by arrow, Home and End, wrapping around', () => {
    expect(tabAfterKey('ArrowRight', 0, 3)).toBe(1);
    expect(tabAfterKey('ArrowRight', 2, 3)).toBe(0);
    expect(tabAfterKey('ArrowLeft', 0, 3)).toBe(2);
    expect(tabAfterKey('Home', 2, 3)).toBe(0);
    expect(tabAfterKey('End', 0, 3)).toBe(2);
    expect(tabAfterKey('Enter', 0, 3)).toBeNull();
  });

  function setup(): { fixture: ComponentFixture<TabsHost>; tabs: HTMLButtonElement[] } {
    // TestBed puts the fixture's root element in the document, so focus() works on the tabs.
    const fixture = TestBed.createComponent(TabsHost);
    fixture.detectChanges();
    return { fixture, tabs: findAll<HTMLButtonElement>(root(fixture), '[role="tab"]') };
  }

  function press(tab: HTMLElement, key: string): void {
    tab.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }));
  }

  it('has one tab in the Tab order, selected, and a panel that it labels', () => {
    const { fixture, tabs } = setup();
    expect(find(root(fixture), '[role="tablist"]').getAttribute('aria-label')).toBe('Sezioni');
    expect(tabs.map((tab) => tab.getAttribute('aria-selected'))).toEqual(['true', 'false', 'false']);
    expect(tabs.map((tab) => tab.getAttribute('tabindex'))).toEqual(['0', '-1', '-1']);
    const panel = find(root(fixture), '[role="tabpanel"]');
    expect(panel.getAttribute('aria-labelledby')).toBe(nth(tabs, 0).id);
    expect(nth(tabs, 0).getAttribute('aria-controls')).toBe(panel.id);
    expect(textOf(panel)).toBe('profile');
  });

  it('selects a clicked tab', () => {
    const { fixture, tabs } = setup();
    nth(tabs, 1).click();
    fixture.detectChanges();
    expect(fixture.componentInstance.selected()).toBe('memory');
    expect(nth(tabs, 1).getAttribute('aria-selected')).toBe('true');
    expect(nth(tabs, 1).getAttribute('tabindex')).toBe('0');
    expect(nth(tabs, 0).getAttribute('tabindex')).toBe('-1');
  });

  it('moves the selection and the focus with the keyboard', () => {
    const { fixture, tabs } = setup();
    nth(tabs, 0).focus();
    press(nth(tabs, 0), 'ArrowRight');
    fixture.detectChanges();
    expect(fixture.componentInstance.selected()).toBe('memory');
    expect(document.activeElement).toBe(nth(tabs, 1));

    press(nth(tabs, 1), 'End');
    fixture.detectChanges();
    expect(fixture.componentInstance.selected()).toBe('scene');
    expect(document.activeElement).toBe(nth(tabs, 2));

    press(nth(tabs, 2), 'ArrowRight');
    fixture.detectChanges();
    expect(fixture.componentInstance.selected()).toBe('profile');
    expect(document.activeElement).toBe(nth(tabs, 0));
  });

  it('is a single row of text while no tab has an icon, and the panel is reachable by Tab', () => {
    const { fixture, tabs } = setup();
    expect(find(root(fixture), '[role="tablist"]').classList.contains('text')).toBe(true);
    expect(findAll(root(fixture), 'ob-icon').length).toBe(0);
    expect(textOf(find(nth(tabs, 1), '.label'))).toBe('Ricordi');
    expect(find(root(fixture), '[role="tabpanel"]').getAttribute('tabindex')).toBe('0');
  });

  it('draws each icon above its label', () => {
    const { fixture } = setup();
    fixture.componentInstance.tabs.set([
      { id: 'profile', label: 'Profilo', icon: 'user-round' },
      { id: 'memory', label: 'Ricordi', icon: 'brain' },
    ]);
    fixture.detectChanges();
    const list = find(root(fixture), '[role="tablist"]');
    expect(list.classList.contains('text')).toBe(false);
    const first = nth(findAll(list, '[role="tab"]'), 0);
    expect(find(first, 'svg use').getAttribute('href')).toContain('#user-round');
    expect(find(first, 'svg').getAttribute('aria-hidden')).toBe('true');
    expect(first.lastElementChild?.classList.contains('label')).toBe(true);
  });

  it('keeps the first tab reachable while the selection names no tab', () => {
    const { fixture, tabs } = setup();
    fixture.componentInstance.selected.set('gone');
    fixture.detectChanges();
    expect(tabs.map((tab) => tab.getAttribute('tabindex'))).toEqual(['0', '-1', '-1']);
    expect(nth(tabs, 0).getAttribute('aria-selected')).toBe('true');
  });
});
