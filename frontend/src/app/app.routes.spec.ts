import { Location } from '@angular/common';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Route, provideRouter, withComponentInputBinding } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';

import catalog from '../i18n/it.json';
import { routes } from './app.routes';
import { EVENTS_SOCKET_FACTORY, SocketLike } from './core/realtime/events-socket';

// The table of docs/frontend.md (Routes), without the leading slash.
const DOCUMENTED_PATHS = [
  'chats',
  'chats/:conversationId',
  'chats/:conversationId/details',
  'characters',
  'characters/new',
  'characters/import/:importId',
  'characters/:id',
  'characters/:id/edit',
  'characters/:id/memory',
  'characters/:id/lore',
  'gallery',
  'scenarios',
  'worlds',
  'worlds/:id',
  'settings',
  'settings/models',
  'settings/resources',
  'settings/personas',
  'settings/data',
];

/**
 * The screen routes with their full paths. A parent with children stands for its children ('' is the parent's path);
 * a componentless child shows its parent's screen, so it takes the parent's component and keeps its own `data`.
 */
function flatten(table: readonly Route[], prefix = '', parent?: Route): Route[] {
  return table
    .filter((route) => route.redirectTo === undefined)
    .flatMap((route): Route[] => {
      const path = [prefix, route.path ?? ''].filter((part) => part !== '').join('/');
      const own = route.loadComponent === undefined && parent !== undefined;
      const { children, ...screen } = own ? { ...parent, ...route, data: { ...parent.data, ...route.data } } : route;
      const leaf = children === undefined || children.length === 0;
      return leaf ? [{ ...screen, path }] : flatten(children, path, { ...screen, path });
    });
}

describe('routes', () => {
  it('has exactly the documented screens, each loaded lazily with a catalog title', () => {
    const screens = flatten(routes);
    expect(screens.map((route) => route.path)).toEqual(DOCUMENTED_PATHS);
    for (const route of screens) {
      expect(route.loadComponent, route.path).toBeTypeOf('function');
      expect(route.component, route.path).toBeUndefined();
      expect(Object.keys(catalog), route.path).toContain(route.data?.['screen']);
    }
  });

  it('loads the chats layout for /chats, around the placeholder and the conversation with its details', () => {
    const chats = routes.find((route) => route.path === 'chats');
    expect(chats?.loadComponent).toBeTypeOf('function');
    expect(chats?.children?.map((route) => route.path)).toEqual(['', ':conversationId']);
    // The chat and its details are componentless children of one conversation route, so the screen stays mounted
    // while the details open and close (P13.9).
    const conversation = chats?.children?.[1];
    expect(conversation?.loadComponent).toBeTypeOf('function');
    expect(conversation?.children?.map((route) => route.path)).toEqual(['', 'details']);
    for (const child of conversation?.children ?? []) {
      expect(child.loadComponent).toBeUndefined();
      expect(child.component).toBeUndefined();
    }
  });

  it('redirects the root and unknown paths to the chat list', async () => {
    // The chat list requests its rows on entry, so it needs an HTTP client; the requests stay unanswered here.
    TestBed.configureTestingModule({
      providers: [provideRouter(routes, withComponentInputBinding()), provideHttpClient(), provideHttpClientTesting()],
    });
    const harness = await RouterTestingHarness.create();

    await harness.navigateByUrl('/');
    expect(TestBed.inject(Location).path()).toBe('/chats');

    await harness.navigateByUrl('/does-not-exist');
    expect(TestBed.inject(Location).path()).toBe('/chats');
  });

  it('renders a placeholder screen with its title and the not-available note', async () => {
    TestBed.configureTestingModule({ providers: [provideRouter(routes, withComponentInputBinding())] });
    const harness = await RouterTestingHarness.create();

    await harness.navigateByUrl('/settings/data');
    const heading = harness.routeNativeElement?.querySelector('h1');
    expect(heading?.textContent?.trim()).toBe('Dati');
    expect(harness.routeNativeElement?.textContent).toContain('Questa schermata non è ancora disponibile.');
  });

  it('renders the settings hub at /settings instead of the placeholder', async () => {
    // The hub requests its data and follows the resources on entry; the requests stay unanswered and the socket idle.
    const idleSocket: SocketLike = {
      onopen: null,
      onmessage: null,
      onclose: null,
      onerror: null,
      send: () => undefined,
      close: () => undefined,
    };
    TestBed.configureTestingModule({
      providers: [
        provideRouter(routes, withComponentInputBinding()),
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => idleSocket },
      ],
    });
    const harness = await RouterTestingHarness.create();

    await harness.navigateByUrl('/settings');
    const heading = harness.routeNativeElement?.querySelector('h1');
    expect(heading?.textContent?.trim()).toBe('Impostazioni');
    expect(harness.routeNativeElement?.querySelector('lyr-settings-screen, .ob-page')).not.toBeNull();
    expect(harness.routeNativeElement?.textContent).not.toContain('Questa schermata non è ancora disponibile.');
  });

  it('renders the Personaggi screen at /characters instead of the placeholder', async () => {
    // The screen requests the characters on entry; the request stays unanswered, so the loading state shows.
    TestBed.configureTestingModule({
      providers: [provideRouter(routes, withComponentInputBinding()), provideHttpClient(), provideHttpClientTesting()],
    });
    const harness = await RouterTestingHarness.create();

    await harness.navigateByUrl('/characters');
    const heading = harness.routeNativeElement?.querySelector('h1');
    expect(heading?.textContent?.trim()).toBe('Personaggi');
    expect(harness.routeNativeElement?.querySelector('ob-skeleton')).not.toBeNull();
    expect(harness.routeNativeElement?.textContent).not.toContain('Questa schermata non è ancora disponibile.');
  });
});
