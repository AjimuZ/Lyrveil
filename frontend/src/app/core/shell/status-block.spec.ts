import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../api/providers';
import { EVENTS_SOCKET_FACTORY, SocketLike } from '../realtime/events-socket';
import { Resources } from '../../features/resources/resources.model';
import { RESOURCES_POLL_MS } from '../../features/resources/resources-store';
import { StatusBlock } from './status-block';

const idleSocket: SocketLike = {
  onopen: null,
  onmessage: null,
  onclose: null,
  onerror: null,
  send: () => undefined,
  close: () => undefined,
};

function resources(state: string): Resources {
  return {
    gpu: { state, label_key: null, desired_mode: 'llm', draining: false, blocked_reason: null, blocked_vram: null },
    vram: { device_name: 'Fake GPU', total_mib: 12288, used_mib: 5325, free_mib: 6963 },
    queue: {
      queued: 0,
      running: 0,
      by_mode: { llm: { queued: 0, running: 0 }, image: { queued: 0, running: 0 }, none: { queued: 0, running: 0 } },
    },
    model: { profile_id: 'text-a', display_name: 'Testo A', level: 'A', context_size: 8192 },
  };
}

const isResources = (request: { url: string }): boolean => request.url === '/api/v1/system/resources';

/** A `matchMedia` whose answer a test sets and flips. */
function fakeMatchMedia(initial: boolean) {
  const listeners = new Set<(event: { matches: boolean }) => void>();
  const list = {
    matches: initial,
    addEventListener: (_type: string, listener: (event: { matches: boolean }) => void) => listeners.add(listener),
    removeEventListener: (_type: string, listener: (event: { matches: boolean }) => void) => listeners.delete(listener),
  };
  return {
    matchMedia: () => list,
    flip(matches: boolean) {
      list.matches = matches;
      listeners.forEach((listener) => listener({ matches }));
    },
  };
}

describe('StatusBlock', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<StatusBlock>;
  let root: HTMLElement;
  const originalMatchMedia = window.matchMedia;

  function install(matches: boolean) {
    const media = fakeMatchMedia(matches);
    Object.defineProperty(window, 'matchMedia', { configurable: true, writable: true, value: media.matchMedia });
    return media;
  }

  async function render(): Promise<void> {
    fixture = TestBed.createComponent(StatusBlock);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    await fixture.whenStable();
  }

  const text = (selector: string): string => (root.querySelector(selector)?.textContent ?? '').replace(/\s+/g, ' ').trim();

  beforeEach(() => {
    vi.useFakeTimers();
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
    fixture.destroy();
    Object.defineProperty(window, 'matchMedia', { configurable: true, writable: true, value: originalMatchMedia });
    vi.useRealTimers();
    backend.verify();
  });

  it('says what each runtime does in words, with the card memory, and names the cluster with the summary', async () => {
    install(true);
    await render();
    backend.expectOne(isResources).flush(resources('LLM_READY'));
    await vi.advanceTimersByTimeAsync(0);
    fixture.detectChanges();

    const section = root.querySelector('section');
    expect(section?.getAttribute('aria-label')).toBe('Stato delle risorse');
    expect(text('.full .local')).toContain('Tutto in locale');
    const rows = Array.from(root.querySelectorAll('.full .row')).map((row) =>
      Array.from(row.querySelectorAll('.row-label, .row-value, .numbers'), (part) => part.textContent?.trim()).join(' '),
    );
    // The commas are hidden; they pace the link's name.
    expect(rows).toEqual(['Testo Pronto,', 'Immagini In pausa,', 'Scheda video 5,2 di 12 GB']);
    // The full link is named by its own text; the cluster, which shows no words, by the same summary as a label.
    expect(text('a.resources')).toBe('Risorse AI: tutto in locale. Testo Pronto, Immagini In pausa, Scheda video 5,2 di 12 GB');
    expect(root.querySelector('a.resources')?.hasAttribute('aria-label')).toBe(false);
    expect(root.querySelector('a.cluster')?.getAttribute('aria-label')).toBe(
      'Risorse AI: tutto in locale. Testo: pronto; immagini: in pausa; scheda video: 5,2 di 12 GB.',
    );
    const links = Array.from(root.querySelectorAll('a'));
    expect(links.every((link) => link.getAttribute('href') === '/settings/resources')).toBe(true);
    // The model and card names show only as tooltips.
    expect(root.querySelector('.full .row')?.getAttribute('title')).toBe('Testo A');
    expect(root.querySelector('.full .gpu')?.getAttribute('title')).toBe('Fake GPU');
    expect((fixture.nativeElement as HTMLElement).style.getPropertyValue('--vram-used')).toBe('43.3%');
    // No region or meter name of the Risorse AI screen is reused.
    expect(root.querySelector('[role="meter"], [role="region"]')).toBeNull();
  });

  it('never guesses a state it could not read', async () => {
    install(true);
    await render();
    backend.expectOne(isResources).flush({ ...resources('WARMING_UP'), vram: null });
    await vi.advanceTimersByTimeAsync(0);
    fixture.detectChanges();
    expect(text('.full .row .row-value')).toBe('Non disponibile,');
    expect(text('.full .gpu .numbers')).toBe('Non disponibile');
    expect(root.querySelector('a.cluster')?.getAttribute('aria-label')).toBe(
      'Risorse AI: tutto in locale. Testo: non disponibile; immagini: non disponibile; scheda video: non disponibile.',
    );
  });

  it('holds the resources only while the viewport is at least 640 px wide', async () => {
    const media = install(false);
    await render();
    await vi.advanceTimersByTimeAsync(RESOURCES_POLL_MS);
    backend.expectNone(isResources);

    media.flip(true);
    backend.expectOne(isResources).flush(resources('IDLE'));
    await vi.advanceTimersByTimeAsync(RESOURCES_POLL_MS);
    backend.expectOne(isResources).flush(resources('IDLE'));

    media.flip(false);
    await vi.advanceTimersByTimeAsync(RESOURCES_POLL_MS * 2);
    backend.expectNone(isResources);

    media.flip(true);
    backend.expectOne(isResources).flush(resources('IDLE'));
    fixture.destroy();
    await vi.advanceTimersByTimeAsync(RESOURCES_POLL_MS * 2);
    backend.expectNone(isResources);
  });
});
