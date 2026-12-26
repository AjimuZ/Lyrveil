import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { EVENTS_SOCKET_FACTORY } from '../../core/realtime/events-socket';
import { ModelDownloadsStore } from './model-downloads-store';
import { missingBytes, percentOf } from './model-downloads.model';
import { TestSocket, download, downloadable, item, overview } from './model-downloads.testing';

const URL = '/api/v1/settings/models/download';

/** Lets the promise of an answer that was flushed reach the store. */
const settle = () => new Promise((resolve) => setTimeout(resolve));

describe('ModelDownloadsStore', () => {
  let store: ModelDownloadsStore;
  let backend: HttpTestingController;
  let socket: TestSocket;

  beforeEach(() => {
    socket = new TestSocket();
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClientTesting(),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => socket },
      ],
    });
    store = TestBed.inject(ModelDownloadsStore);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    backend.verify();
  });

  /** A first holder with its overview answered. */
  async function start(first = overview()): Promise<void> {
    store.acquire();
    backend.expectOne(URL).flush(first);
    await settle();
  }

  it('reads the overview once for two views that appear together, and again for a later one', async () => {
    store.acquire();
    store.acquire();
    backend.expectOne(URL).flush(overview({ download: download() }));
    await settle();
    expect(store.open()?.state).toBe('downloading');
    expect(store.available()).toBeGreaterThan(0);
    expect(store.profile('piccolo')?.state).toBe('missing');
    expect(store.profile('custom-1')).toBeUndefined();

    store.acquire();
    backend.expectOne(URL).flush(overview());
    await settle();
    expect(store.open()).toBeNull();
  });

  it('follows the events while somebody holds it, and stops after the last one', async () => {
    await start(overview({ download: download() }));
    socket.tell(download({ done_bytes: 5 }));
    expect(store.open()?.done_bytes).toBe(5);

    store.release();
    socket.tell(download({ done_bytes: 9 }));
    expect(store.open()?.done_bytes).toBe(5);
    store.release();
  });

  it('reads the overview again when a model arrives and when the download ends, not for each piece', async () => {
    const two = [item('piccolo'), item('img', { state: 'waiting' })];
    await start(overview({ download: download({ profiles: two }) }));
    socket.tell(download({ profiles: two, done_bytes: 7 }));
    backend.expectNone(URL);

    socket.tell(download({ profiles: [item('piccolo', { state: 'ready' }), item('img')] }));
    backend.expectOne(URL).flush(overview({ download: download() }));
    await settle();

    socket.tell(download({ state: 'completed' }));
    expect(store.open()).toBeNull();
    expect(store.told()?.state).toBe('completed');
    backend.expectOne(URL).flush(overview({ profiles: [downloadable('piccolo', { state: 'verified' })] }));
    await settle();
    expect(store.profile('piccolo')?.state).toBe('verified');
    expect(store.told()?.state).toBe('completed');
  });

  it('keeps an event that overtakes the answer of a read', async () => {
    await start(overview({ download: download() }));
    const read = store.refresh();
    const request = backend.expectOne(URL);
    socket.tell(download({ state: 'paused' }));
    request.flush(overview({ download: download() }));
    await read;
    expect(store.open()?.state).toBe('paused');
  });

  it('asks for the overview when an event tells of a download it did not know, and drops the older read', async () => {
    store.acquire();
    const older = backend.expectOne(URL);
    socket.tell(download());
    const newer = backend.expectOne(URL);
    newer.flush(overview({ download: download(), available_bytes: 7 }));
    older.flush(overview({ available_bytes: 9 }));
    await settle();
    expect(store.open()?.state).toBe('downloading');
    expect(store.available()).toBe(7);
  });

  it('forgets a download that ended while the connection was lost', async () => {
    await start(overview({ download: download() }));
    socket.resync();
    backend.expectOne(URL).flush(overview());
    await settle();
    expect(store.open()).toBeNull();
    expect(store.told()).toBeNull();
  });

  it('ignores an event that is not a download', async () => {
    await start(overview({ download: download() }));
    socket.receive({ v: 1, id: 90, type: 'model.download', ts: '', data: { download: { state: 'dancing', profiles: [] } } });
    socket.receive({ v: 1, id: 91, type: 'model.download', ts: '', data: {} });
    expect(store.open()?.state).toBe('downloading');
  });

  it('starts a download with the accepted licenses, and pauses, resumes and cancels it', async () => {
    await start();
    const started = store.start(['piccolo', 'img']);
    expect(store.busy()).toBe(true);
    const post = backend.expectOne(URL);
    expect(post.request.method).toBe('POST');
    expect(post.request.body).toEqual({ profiles: ['piccolo', 'img'], accept_licenses: true });
    post.flush(overview({ download: download({ state: 'starting' }) }));
    expect(await started).toBe(true);
    expect(store.busy()).toBe(false);
    expect(store.open()?.state).toBe('starting');

    const paused = store.pause();
    backend.expectOne(`${URL}/pause`).flush(overview({ download: download({ state: 'paused' }) }));
    await paused;
    expect(store.open()?.state).toBe('paused');

    const resumed = store.resume();
    backend.expectOne(`${URL}/resume`).flush(overview({ download: download({ state: 'starting' }) }));
    await resumed;

    const cancelled = store.cancel();
    const remove = backend.expectOne(URL);
    expect(remove.request.method).toBe('DELETE');
    remove.flush(overview({ download: download({ state: 'cancelling' }) }));
    await cancelled;
    expect(store.open()?.state).toBe('cancelling');
  });

  it('tells a refusal, reads the overview after it, and runs one command at a time', async () => {
    await start();
    const refused = store.start(['piccolo']);
    expect(await store.pause()).toBe(false);
    backend
      .expectOne(URL)
      .flush({ code: 'ORCHESTRATOR_UNAVAILABLE', detail: 'Non risponde.' }, { status: 503, statusText: 'Unavailable' });
    expect(await refused).toBe(false);
    expect(store.actionError()?.detail).toBe('Non risponde.');
    // The server may have recorded the request before the refusal.
    backend.expectOne(URL).flush(overview({ download: download({ state: 'starting' }) }));
    await settle();
    expect(store.open()?.state).toBe('starting');

    store.clearActionError();
    expect(store.actionError()).toBeNull();
  });

  it('names the models that a chat needs and that are not there', async () => {
    store.acquire();
    expect(store.missing()).toEqual([]);
    backend.expectOne(URL).flush(
      overview({
        profiles: [
          downloadable('piccolo', { needed: true }),
          downloadable('altro'),
          downloadable('img', { kind: 'image', needed: true, state: 'verified' }),
          downloadable('grande', { needed: true, runs_here: false }),
        ],
      }),
    );
    await settle();
    expect(store.missing().map((one) => one.id)).toEqual(['piccolo']);
  });

  it('names the models of the voice messages that are not there', async () => {
    store.acquire();
    expect(store.missingSpeech()).toBe('');
    backend.expectOne(URL).flush(
      overview({
        profiles: [
          downloadable('piccolo'),
          downloadable('ascolta', { kind: 'speech', task: 'transcription', state: 'size_mismatch' }),
          downloadable('parla', { kind: 'speech', task: 'speech', state: 'verified' }),
          downloadable('guarda', { kind: 'vision' }),
        ],
      }),
    );
    await settle();
    expect(store.missingSpeech()).toBe('ascolta');
  });

  it('keeps the values of before when a read fails', async () => {
    await start(overview({ download: download() }));
    const read = store.refresh();
    backend.expectOne(URL).flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    await read;
    expect(store.error()?.code).toBe('INTERNAL');
    expect(store.open()?.state).toBe('downloading');
    expect(store.profiles()).toHaveLength(1);
  });
});

describe('the numbers of a download', () => {
  it('rounds the percent down, so 100 means that nothing is missing', () => {
    expect(percentOf({ done_bytes: 999, total_bytes: 1000 })).toBe(99);
    expect(percentOf({ done_bytes: 1000, total_bytes: 1000 })).toBe(100);
    expect(percentOf({ done_bytes: 1200, total_bytes: 1000 })).toBe(100);
    expect(percentOf({ done_bytes: 0, total_bytes: 0 })).toBe(0);
  });

  it('counts what an earlier download left, and never less than nothing', () => {
    expect(missingBytes(downloadable('a', { bytes: 10, present_bytes: 4 }))).toBe(6);
    expect(missingBytes(downloadable('a', { bytes: 10, present_bytes: 12 }))).toBe(0);
  });
});
