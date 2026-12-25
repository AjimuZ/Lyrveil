import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { EVENTS_SOCKET_FACTORY } from '../../core/realtime/events-socket';
import { find, findAll, nth, textOf } from '../../shared/ui/test-dom';
import { DownloadDialog } from './download-dialog';
import { DownloadOverview } from './model-downloads.model';
import { GIGABYTE, TestSocket, download, downloadable, overview } from './model-downloads.testing';

const URL = '/api/v1/settings/models/download';

const TWO = overview({
  profiles: [
    downloadable('piccolo', { present_bytes: GIGABYTE }),
    downloadable('img', { kind: 'image', license: 'Not stated', bytes: 7 * GIGABYTE }),
    downloadable('altro'),
  ],
});

describe('DownloadDialog', () => {
  const original = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };
  let backend: HttpTestingController;
  let fixture: ComponentFixture<DownloadDialog>;
  let root: HTMLElement;
  let started: number;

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
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClientTesting(),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => new TestSocket() },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(DownloadDialog);
    root = fixture.nativeElement as HTMLElement;
    started = 0;
    fixture.componentInstance.started.subscribe(() => (started += 1));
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

  async function open(ids: readonly string[], answer: DownloadOverview = TWO): Promise<void> {
    fixture.componentInstance.open(ids);
    backend.expectOne(URL).flush(answer);
    await settle();
  }

  const accept = () => find<HTMLButtonElement>(root, '.ob-btn--primary');
  const isOpen = () => find<HTMLDialogElement>(root, 'dialog').open;
  /** What the models need and what is free, in this order. */
  const space = () => findAll(root, 'dd').map((value) => textOf(value).replace(/\s+/g, ' '));

  it('shows the size, the license, its link and what it forbids, before anything is fetched', async () => {
    await open(['piccolo', 'img']);
    expect(isOpen()).toBe(true);
    const models = findAll(root, '.model');
    expect(models).toHaveLength(2);

    const first = nth(models, 0);
    expect(textOf(find(first, '.model-size'))).toMatch(/^3\sGB$/);
    const link = find<HTMLAnchorElement>(first, 'a');
    expect(textOf(link)).toBe('Apache-2.0');
    expect(link.href).toBe('https://example.test/piccolo');
    expect(link.rel).toContain('noopener');
    expect(textOf(find(first, '.model-terms'))).toContain('Non vieta nessun uso');

    const second = nth(models, 1);
    expect(textOf(second)).toContain('Licenza non indicata');
    expect(textOf(find(second, '.model-terms'))).toContain('decidi tu');
    expect(space()).toEqual(['10 GB', '100 GB']);
    expect(started).toBe(0);
  });

  it('starts one download of all the models once the licenses are accepted, then closes', async () => {
    await open(['piccolo', 'img']);
    accept().click();
    accept().click();
    const post = backend.expectOne(URL);
    expect(post.request.body).toEqual({ profiles: ['piccolo', 'img'], accept_licenses: true });
    fixture.detectChanges();
    expect(accept().getAttribute('aria-busy')).toBe('true');
    // The download opens whatever is pressed now, so the dialog does not pretend to go back.
    const cancel = find<HTMLButtonElement>(root, '.ob-btn--secondary');
    expect(cancel.getAttribute('aria-disabled')).toBe('true');
    cancel.click();
    fixture.detectChanges();
    expect(isOpen()).toBe(true);

    post.flush({ ...TWO, download: download({ state: 'starting' }) });
    await settle();
    expect(isOpen()).toBe(false);
    expect(started).toBe(1);
  });

  it('starts nothing without the space, and says why', async () => {
    await open(['piccolo', 'img'], { ...TWO, available_bytes: 9 * GIGABYTE });
    expect(textOf(find(root, '[role="alert"]'))).toContain("non c'è abbastanza spazio");
    expect(accept().getAttribute('aria-disabled')).toBe('true');
    expect(accept().getAttribute('aria-describedby')).toBe('download-no-space');
    accept().click();
    backend.expectNone(URL);
  });

  it('leaves the decision to the server when the space is not known', async () => {
    await open(['piccolo'], { ...TWO, available_bytes: null });
    expect(space()).toEqual(['3 GB', 'Non disponibile']);
    expect(accept().hasAttribute('aria-disabled')).toBe(false);
  });

  it('stays open with the reason when the server refuses', async () => {
    await open(['piccolo']);
    accept().click();
    backend
      .expectOne(URL)
      .flush({ code: 'DOWNLOADER_MISSING', detail: 'Riavvia Lyrveil.' }, { status: 409, statusText: 'Conflict' });
    await settle();
    backend.expectOne(URL).flush(TWO);
    await settle();
    expect(isOpen()).toBe(true);
    expect(textOf(find(root, '[role="alert"]'))).toBe('Riavvia Lyrveil.');
    expect(started).toBe(0);
  });

  it('accepts nothing while a license is not on screen, and tells why', async () => {
    fixture.componentInstance.open(['piccolo']);
    fixture.detectChanges();
    accept().click();
    backend.expectOne(URL).flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    await settle();
    expect(find(root, '[role="alert"]')).toBeTruthy();
    expect(accept().getAttribute('aria-disabled')).toBe('true');
    accept().click();
    backend.expectNone(URL);
  });

  it('closes with Annulla and asks nothing', async () => {
    await open(['piccolo']);
    find<HTMLButtonElement>(root, '.ob-btn--secondary').click();
    await settle();
    expect(isOpen()).toBe(false);
    expect(findAll(root, '.model')).toHaveLength(0);
  });
});
