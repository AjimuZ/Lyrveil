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

/** The screen routes with their full paths: a parent with children stands for its children ('' is the parent's path). */
function flatten(table: readonly Route[], prefix = ''): Route[] {
  return table
    .filter((route) => route.redirectTo === undefined)
    .flatMap((route) => {
      const path = [prefix, route.path ?? ''].filter((part) => part !== '').join('/');
      return route.children === undefined ? [{ ...route, path }] : flatten(route.children, path);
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

  it('loads the chats layout for /chats, around the placeholder, the conversation and its details', () => {
    const chats = routes.find((route) => route.path === 'chats');
    expect(chats?.loadComponent).toBeTypeOf('function');
    expect(chats?.children?.map((route) => route.path)).toEqual(['', ':conversationId', ':conversationId/details']);
    // Only the details route asks the conversation screen to show its details at once.
    expect(chats?.children?.map((route) => route.data?.['details'] ?? false)).toEqual([false, false, true]);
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
});
