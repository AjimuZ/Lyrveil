import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { EVENTS_SOCKET_FACTORY } from '../../core/realtime/events-socket';
import { find, findAll, nth, textOf } from '../../shared/ui/test-dom';
import { ModelDownloadCard } from './model-download-card';
import { ModelDownloadsStore } from './model-downloads-store';
import { ModelDownload } from './model-downloads.model';
import { TestSocket, download, item, overview } from './model-downloads.testing';

const URL = '/api/v1/settings/models/download';

describe('ModelDownloadCard', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<ModelDownloadCard>;
  let root: HTMLElement;
  let socket: TestSocket;
  let store: ModelDownloadsStore;

  beforeEach(() => {
    socket = new TestSocket();
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClientTesting(),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => socket },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    store = TestBed.inject(ModelDownloadsStore);
    store.acquire();
    fixture = TestBed.createComponent(ModelDownloadCard);
    root = fixture.nativeElement as HTMLElement;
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

  async function show(open: ModelDownload | null): Promise<void> {
    backend.expectOne(URL).flush(overview({ download: open }));
    await settle();
  }

  const button = (name: string): HTMLButtonElement => {
    const found = findAll<HTMLButtonElement>(root, 'button').find((one) => textOf(one).trim() === name);
    if (found === undefined) {
      throw new Error(`no button named ${name}`);
    }
    return found;
  };
  const text = () => textOf(root).replace(/\s+/g, ' ');

  it('shows nothing while no download is open', async () => {
    await show(null);
    expect(text().trim()).toBe('');
  });

  it('shows the percent, the bytes, the speed and the time left', async () => {
    await show(download({ bytes_per_second: 11.5 * 1024 ** 2, seconds_left: 700 }));
    expect(find(root, '[role="progressbar"]').getAttribute('aria-valuenow')).toBe('25');
    expect(text()).toContain('Sto scaricando. Intanto puoi usare Lyrveil.');
    expect(text()).toContain('25%');
    expect(text()).toContain('1 GB di 4 GB');
    expect(text()).toContain('11,5 MB/s');
    expect(text()).toContain('Tempo rimasto: circa 12 minuti');
    expect(text()).toContain('Profilo piccolo');
  });

  it('says less when less is known, and rounds a long time to half hours', async () => {
    await show(download());
    expect(text()).not.toContain('Tempo rimasto');
    expect(text()).not.toContain('MB/s');
    socket.tell(download({ seconds_left: 5400 }));
    fixture.detectChanges();
    expect(text()).toContain('circa 1,5 ore');
    socket.tell(download({ seconds_left: 20 }));
    fixture.detectChanges();
    expect(text()).toContain('meno di un minuto');
  });

  it('lists the state of each model when there are more', async () => {
    await show(download({ profiles: [item('piccolo'), item('img', { state: 'waiting' })] }));
    const rows = findAll(root, '.models li').map((row) => textOf(row).replace(/\s+/g, ' ').trim());
    expect(nth(rows, 0)).toContain('In download 25%');
    expect(nth(rows, 1)).toContain('In attesa');
  });

  it('changes Pausa into Riprendi, and Riprova after a failure that it explains', async () => {
    await show(download());
    button('Pausa').click();
    backend.expectOne(`${URL}/pause`).flush(overview({ download: download({ state: 'paused' }) }));
    await settle();
    expect(text()).toContain('In pausa. Quello che è arrivato resta.');
    button('Riprendi').click();
    backend.expectOne(`${URL}/resume`).flush(overview({ download: download({ state: 'starting' }) }));
    await settle();
    expect(button('Pausa')).toBeTruthy();

    socket.tell(download({ state: 'failed', error: { code: 'NO_INTERNET', detail: 'Internet non risponde.' } }));
    fixture.detectChanges();
    expect(text()).toContain('Internet non risponde.');
    button('Riprova').click();
    backend.expectOne(`${URL}/resume`).flush(overview({ download: download({ state: 'starting' }) }));
    await settle();
    expect(text()).not.toContain('Internet non risponde.');
  });

  it('asks before it cancels, with the focus on the safe answer', async () => {
    await show(download());
    button('Annulla').click();
    await settle();
    expect(text()).toContain('Annullare il download? I file non finiti vengono eliminati.');
    expect(document.activeElement).toBe(button('Continua'));
    button('Continua').click();
    await settle();
    expect(document.activeElement).toBe(button('Annulla'));
    backend.expectNone(URL);

    button('Annulla').click();
    await settle();
    button('Annulla il download').click();
    const request = backend.expectOne(URL);
    expect(request.request.method).toBe('DELETE');
    request.flush(overview({ download: download({ state: 'cancelling' }) }));
    await settle();
    expect(document.activeElement).toBe(find(root, '#models-download-title'));
    expect(button('Pausa').getAttribute('aria-disabled')).toBe('true');
    button('Pausa').click();
    button('Annulla').click();
    backend.expectNone(`${URL}/pause`);
    expect(text()).not.toContain('Annullare il download?');
  });

  it('hands the focus to the heading of the page when the download ends under it', async () => {
    const main = document.createElement('main');
    main.append(document.createElement('h1'));
    document.body.append(main);
    await show(download());
    fixture.componentInstance.focus();
    expect(document.activeElement).toBe(find(root, '#models-download-title'));

    socket.tell(download({ state: 'completed' }));
    await settle();
    backend.expectOne(URL).flush(overview());
    await settle();
    expect(findAll(root, 'section')).toHaveLength(0);
    expect(document.activeElement).toBe(find(main, 'h1'));
    main.remove();
  });
});
