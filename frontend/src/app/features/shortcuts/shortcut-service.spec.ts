// ShortcutService stands aside while a popover menu is open, as it does for a modal dialog.
import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';

import { ChatsStore } from '../chats/chats-store';
import { ShortcutService } from './shortcut-service';

const ctrlK = (): KeyboardEvent => new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, cancelable: true });

describe('ShortcutService', () => {
  let service: ShortcutService;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideRouter([]), { provide: ChatsStore, useValue: { items: signal([]), reload: () => Promise.resolve() } }],
    });
    service = TestBed.inject(ShortcutService);
    vi.spyOn(TestBed.inject(Router), 'navigateByUrl').mockResolvedValue(true);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('acts on a shortcut when nothing covers the page', () => {
    const event = ctrlK();
    service.handle(event);
    expect(event.defaultPrevented).toBe(true);
    expect(service.pending()).toBe('search');
  });

  it('does nothing while a popover is open, so its keys stay with the menu', () => {
    const query = document.querySelector.bind(document);
    const withPopover = (selector: string): Element | null => (selector === ':popover-open' ? document.body : query(selector));
    vi.spyOn(document, 'querySelector').mockImplementation(withPopover as typeof document.querySelector);
    const event = ctrlK();
    service.handle(event);
    expect(event.defaultPrevented).toBe(false);
    expect(service.pending()).toBeNull();
  });
});
