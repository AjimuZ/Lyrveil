import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { EVENTS_SOCKET_FACTORY } from '../../core/realtime/events-socket';
import { find, findAll, textOf } from '../../shared/ui/test-dom';
import { FirstStartCard } from './first-start-card';
import { ModelDownloadsStore } from './model-downloads-store';
import { DownloadOverview } from './model-downloads.model';
import { GIGABYTE, TestSocket, download, downloadable, item, overview } from './model-downloads.testing';

const URL = '/api/v1/settings/models/download';

/** A new installation: both needed models are missing, and so are an optional voice and a second text model. */
function files(overrides: Partial<DownloadOverview> = {}): DownloadOverview {
  return overview({
    profiles: [
      downloadable('testo', { needed: true, present_bytes: GIGABYTE }),
      downloadable('altro'),
      downloadable('anime', { kind: 'image', needed: true, bytes: 7 * GIGABYTE }),
      downloadable('voce', { kind: 'speech' }),
      downloadable('occhio', { kind: 'vision' }),
    ],
    ...overrides,
  });
}

describe('FirstStartCard', () => {
  const original = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };
  let backend: HttpTestingController;
  let store: ModelDownloadsStore;
  let socket: TestSocket;
  let fixture: ComponentFixture<FirstStartCard>;
  let root: HTMLElement;

  beforeAll(() => {
    // jsdom does not implement modal dialogs: the stubs keep the attribute and the close event of a browser.
    HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
      this.setAttribute('open', '');
    };
    HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
      this.removeAttribute('open');
      this.dispatchEvent(new Event('close'));
    };
  });

  afterAll(() => {
    HTMLDialogElement.prototype.showModal = original.showModal;
    HTMLDialogElement.prototype.close = original.close;
  });

  beforeEach(() => {
    socket = new TestSocket();
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => socket },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    store = TestBed.inject(ModelDownloadsStore);
    fixture = TestBed.createComponent(FirstStartCard);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    // The shell holds the store.
    store.acquire();
  });

  afterEach(() => {
    store.release();
    fixture.destroy();
    backend.verify();
  });

  async function settle(): Promise<void> {
    await new Promise((resolve) => setTimeout(resolve));
    fixture.detectChanges();
    await fixture.whenStable();
  }

  async function answer(told: DownloadOverview): Promise<void> {
    backend.expectOne(URL).flush(told);
    await settle();
  }

  const card = () => root.querySelector('section');
  const text = () => textOf(card() ?? root).replace(/\s+/g, ' ');

  it('shows nothing before the answer, nor when the needed models are there', async () => {
    expect(card()).toBeNull();
    await answer(
      files({ profiles: [downloadable('testo', { needed: true, state: 'verified' }), downloadable('voce', { kind: 'speech' })] }),
    );
    expect(card()).toBeNull();
  });

  it('offers the two needed models with what is left of each, and downloads both with one button', async () => {
    await answer(files());
    expect(text()).toContain('Per iniziare servono due modelli');
    const rows = findAll(root, '.model').map((row) => textOf(row).replace(/\s+/g, ' '));
    expect(rows).toHaveLength(2);
    expect(rows[0]).toContain('Per le risposte');
    expect(rows[0]).toContain('Profilo testo');
    expect(rows[0]).toContain('3 GB');
    expect(rows[1]).toContain('Per le immagini');
    expect(rows[1]).toContain('7 GB');

    find<HTMLButtonElement>(root, 'section button').click();
    await answer(files());
    expect(find<HTMLDialogElement>(root, 'dialog').open).toBe(true);
    find<HTMLButtonElement>(root, 'dialog .ob-btn--primary').click();
    const post = backend.expectOne(URL);
    expect(post.request.body).toEqual({ profiles: ['testo', 'anime'], accept_licenses: true });
    const parts = [item('testo'), item('anime', { state: 'waiting' })];
    post.flush(files({ download: download({ state: 'starting', profiles: parts }) }));
    await settle();

    expect(text()).toContain('Download in corso: 25%');
    expect(card()?.querySelector('button')).toBeNull();
    expect(find(root, 'section a').getAttribute('href')).toBe('/settings/models');
    expect(document.activeElement).toBe(find(root, '#first-start-title'));
  });

  it('keeps the other model when one arrives, and goes when both are there', async () => {
    await answer(files({ download: download({ profiles: [item('testo'), item('anime')] }) }));
    const [first, ...others] = files().profiles;
    const arrived = { ...downloadable('testo', { needed: true }), ...first, state: 'verified' } as const;
    socket.tell(download({ profiles: [item('testo', { state: 'ready' }), item('anime')] }));
    await answer(files({ profiles: [arrived, ...others] }));
    expect(text()).toContain('Serve ancora un modello');
    expect(text()).not.toContain('Profilo testo');

    socket.tell(download({ state: 'completed', profiles: [item('testo', { state: 'ready' }), item('anime', { state: 'ready' })] }));
    await answer(files({ profiles: [arrived, ...others.map((one) => ({ ...one, state: 'verified' }) as const)] }));
    expect(card()).toBeNull();
  });

  it('says when the download stands still, and when it is about other models', async () => {
    await answer(files({ download: download({ state: 'paused', profiles: [item('testo')] }) }));
    expect(text()).toContain('Il download è fermo al 25%');
    socket.tell(download({ profiles: [item('voce')] }));
    await answer(files({ download: download({ profiles: [item('voce')] }) }));
    expect(text()).toContain('È aperto il download di altri modelli');
    expect(card()?.querySelector('button')).toBeNull();
  });

  it('reads again when it appears with something to offer, since a command may have fetched the models', async () => {
    await answer(files());
    fixture.destroy();
    fixture = TestBed.createComponent(FirstStartCard);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    await answer(files({ profiles: [] }));
    expect(card()).toBeNull();
  });
});
