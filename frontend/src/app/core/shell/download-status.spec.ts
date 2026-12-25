import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../api/providers';
import { EVENTS_SOCKET_FACTORY } from '../realtime/events-socket';
import { ModelDownload } from '../../features/models/model-downloads.model';
import { TestSocket, download, overview } from '../../features/models/model-downloads.testing';
import { find, findAll, textOf } from '../../shared/ui/test-dom';
import { Announcer } from './announcer';
import { DownloadStatus } from './download-status';

const URL = '/api/v1/settings/models/download';

describe('DownloadStatus', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<DownloadStatus>;
  let root: HTMLElement;
  let socket: TestSocket;
  let announced: string[];

  beforeEach(() => {
    socket = new TestSocket();
    announced = [];
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => socket },
      ],
    });
    vi.spyOn(TestBed.inject(Announcer), 'announce').mockImplementation((text) => void announced.push(text));
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(DownloadStatus);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
  });

  afterEach(() => {
    fixture.destroy();
    backend.verify();
  });

  async function settle(): Promise<void> {
    await new Promise((resolve) => setTimeout(resolve));
    fixture.detectChanges();
  }

  async function answer(open: ModelDownload | null): Promise<void> {
    backend.expectOne(URL).flush(overview({ download: open }));
    await settle();
  }

  /** The name of the link: its text without the tooltip and the bar, which are hidden from assistive technology. */
  const name = () => {
    const link = find(root, 'a').cloneNode(true) as HTMLElement;
    findAll(link, '[aria-hidden="true"]').forEach((hidden) => hidden.remove());
    return textOf(link).replace(/\s+/g, ' ').trim();
  };

  it('takes no room while no download is open', async () => {
    await answer(null);
    expect(findAll(root, 'a')).toHaveLength(0);
    expect(root.classList).not.toContain('shown');
  });

  it('says what happens with the percent, and leads to the models', async () => {
    await answer(download());
    expect(name()).toBe('Scarico i modelli 25%');
    expect(find(root, 'a').getAttribute('href')).toBe('/settings/models');
    // The shell puts the line between the landmarks, so it is one itself.
    expect(find(root, 'section').getAttribute('aria-label')).toBe('Avanzamento del download');
    expect(root.classList).toContain('shown');
    socket.tell(download({ done_bytes: 2 * 1024 ** 3 }));
    fixture.detectChanges();
    expect(name()).toBe('Scarico i modelli 50%');
    expect(announced).toEqual([]);
  });

  it('announces each stop once and the end, not the state it found at the start', async () => {
    await answer(download({ state: 'paused' }));
    expect(name()).toBe('Download in pausa 25%');
    expect(announced).toEqual([]);

    socket.tell(download());
    fixture.detectChanges();
    socket.tell(download({ state: 'failed' }));
    fixture.detectChanges();
    socket.tell(download({ state: 'failed', done_bytes: 5 }));
    fixture.detectChanges();
    expect(announced).toEqual(['Download non riuscito']);

    socket.tell(download({ state: 'completed' }));
    fixture.detectChanges();
    expect(findAll(root, 'a')).toHaveLength(0);
    expect(announced).toEqual(['Download non riuscito', 'Download dei modelli finito.']);
    await answer(null);
    expect(announced).toHaveLength(2);
  });
});
