import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../api/providers';
import { EVENTS_SOCKET_FACTORY, SocketLike } from '../realtime/events-socket';
import { Conversation } from '../../features/chats/chats.model';
import { UnreadTotal } from '../../features/chats/unread-total';
import { BADGE_MAX, MainNav, NAV_ITEMS, NavItemId, isNavItemCurrent } from './main-nav';

const idleSocket: SocketLike = {
  onopen: null,
  onmessage: null,
  onclose: null,
  onerror: null,
  send: () => undefined,
  close: () => undefined,
};

function chat(id: string, unread: number): Conversation {
  return {
    id,
    character_id: 'c1',
    character_name: 'Alba',
    title: `Chat ${id}`,
    language: null,
    effective_language: 'it',
    status: 'active',
    pinned: false,
    pinned_at: null,
    shares_memory: false,
    debug_mode: false,
    unread_count: unread,
    last_message_at: null,
    created_at: '2026-12-15T10:00:00.000Z',
    updated_at: '2026-12-15T10:00:00.000Z',
  };
}

const isList = (request: { url: string }): boolean => request.url === '/api/v1/conversations';

/** The ids that are current for `url`. */
const currentFor = (url: string): NavItemId[] => NAV_ITEMS.map((item) => item.id).filter((id) => isNavItemCurrent(id, url));

describe('isNavItemCurrent', () => {
  it('marks each destination on its own path and below it', () => {
    expect(currentFor('/chats')).toEqual(['chats']);
    expect(currentFor('/chats/3f2a')).toEqual(['chats']);
    expect(currentFor('/chats?scenario=s1')).toEqual(['chats']);
    expect(currentFor('/characters')).toEqual(['characters']);
    expect(currentFor('/characters/new')).toEqual(['characters']);
    expect(currentFor('/gallery')).toEqual(['gallery']);
    expect(currentFor('/settings')).toEqual(['settings']);
    expect(currentFor('/settings/resources')).toEqual(['settings']);
    expect(currentFor('/settings/personas')).toEqual(['settings']);
  });

  it('keeps Storie current on the scenarios and on the worlds, beside the wide item of each', () => {
    expect(currentFor('/scenarios')).toEqual(['stories', 'scenarios']);
    expect(currentFor('/worlds')).toEqual(['stories', 'worlds']);
    expect(currentFor('/worlds/w1')).toEqual(['stories', 'worlds']);
  });

  it('marks nothing on a path of no destination or a look-alike', () => {
    expect(currentFor('/')).toEqual([]);
    expect(currentFor('/chatsx')).toEqual([]);
    expect(currentFor('/settingsx')).toEqual([]);
  });
});

describe('MainNav', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<MainNav>;
  let root: HTMLElement;

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  /** Renders the navigation at `url` and answers the unread total's read with chats of these unread counts. */
  async function open(url: string, unread: readonly number[] = []): Promise<void> {
    fixture = TestBed.createComponent(MainNav);
    fixture.componentRef.setInput('url', url);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    backend.expectOne(isList).flush({ items: unread.map((count, index) => chat(`c${index}`, count)) });
    await settle();
  }

  const links = (): HTMLAnchorElement[] => Array.from(root.querySelectorAll('a'));
  const link = (label: string): HTMLAnchorElement => {
    const found = links().find((candidate) => candidate.querySelector('.label')?.textContent?.trim() === label);
    if (found === undefined) {
      throw new Error(`no link ${label}`);
    }
    return found;
  };

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => idleSocket },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    TestBed.inject(UnreadTotal).stop();
    backend.verify();
  });

  it('is one named navigation whose links sit outside any list', async () => {
    await open('/chats');
    const navs = root.querySelectorAll('nav');
    expect(navs.length).toBe(1);
    expect(navs[0]?.getAttribute('aria-label')).toBe('Navigazione principale');
    expect(root.querySelectorAll('li, ul').length).toBe(0);
    expect(links().map((anchor) => [anchor.querySelector('.label')?.textContent?.trim(), anchor.getAttribute('href')])).toEqual([
      ['Chat', '/chats'],
      ['Personaggi', '/characters'],
      ['Storie', '/scenarios'],
      ['Scenari', '/scenarios'],
      ['Mondi', '/worlds'],
      ['Immagini', '/gallery'],
      ['Impostazioni', '/settings'],
    ]);
    // Storie is the phones' item, Scenari and Mondi the wide layouts' ones; the stylesheet shows one set.
    expect(link('Storie').classList).toContain('phone-only');
    expect(link('Scenari').classList).toContain('wide-only');
    expect(link('Mondi').classList).toContain('wide-only');
    expect(links().filter((anchor) => anchor.textContent?.includes('Modelli') || anchor.textContent?.includes('Risorse'))).toEqual([]);
  });

  it('marks the current link with aria-current, and Storie with Mondi on a world', async () => {
    await open('/worlds/w1');
    expect(links().filter((anchor) => anchor.getAttribute('aria-current') === 'page').map((anchor) => anchor.textContent?.trim())).toEqual([
      'Storie',
      'Mondi',
    ]);

    fixture.componentRef.setInput('url', '/settings/models');
    fixture.detectChanges();
    expect(link('Impostazioni').getAttribute('aria-current')).toBe('page');
    expect(link('Storie').hasAttribute('aria-current')).toBe(false);
  });

  it('shows the unread total on Chat as hidden digits and a description in words', async () => {
    await open('/gallery', [2, 0, 1]);
    const chats = link('Chat');
    const badge = chats.querySelector('[data-testid="nav-unread-badge"]');
    expect(badge?.textContent?.trim()).toBe('3');
    expect(badge?.getAttribute('aria-hidden')).toBe('true');
    const describedBy = chats.getAttribute('aria-describedby');
    expect(describedBy).toBe('nav-unread');
    expect(root.querySelector(`#${describedBy}`)?.textContent?.trim()).toBe('3 messaggi non letti');
    // The name stays "Chat": the count is a description, so lookups by name do not change with it.
    expect(chats.querySelector('.label')?.textContent?.trim()).toBe('Chat');
  });

  it('shows no badge and no description without unread replies, and caps the digits', async () => {
    await open('/chats', [0]);
    expect(link('Chat').querySelector('[data-testid="nav-unread-badge"]')).toBeNull();
    expect(link('Chat').hasAttribute('aria-describedby')).toBe(false);

    fixture.destroy();
    TestBed.inject(UnreadTotal).stop();
    await open('/chats', [BADGE_MAX + 5]);
    expect(link('Chat').querySelector('[data-testid="nav-unread-badge"]')?.textContent?.trim()).toBe(`${BADGE_MAX}+`);
    expect(root.querySelector('#nav-unread')?.textContent?.trim()).toBe(`${BADGE_MAX + 5} messaggi non letti`);
  });
});
