import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../core/api/providers';
import { PAIRING_LOCATION } from '../../core/lan/lan-pairing';
import { BackupList } from './backups.model';
import { DataScreen } from './data-screen';

const LIST: BackupList = {
  items: [
    { name: 'lyrveil-20261224T090000Z.tar', created_at: '2026-12-24T09:00:00.000Z', bytes: 1.5 * 1024 ** 3, stale: false },
    { name: 'lyrveil-20261223T090000Z.tar', created_at: '2026-12-23T09:00:00.000Z', bytes: 12.25 * 1024 ** 2, stale: true },
  ],
  running: false,
  failure: null,
};

describe('DataScreen', () => {
  let fixture: ComponentFixture<DataScreen>;
  let backend: HttpTestingController;

  const root = (): HTMLElement => fixture.nativeElement as HTMLElement;
  const text = (): string => root().textContent ?? '';
  const makeButton = (): HTMLButtonElement => root().querySelector('button.ob-btn--primary') as HTMLButtonElement;
  const alerts = (): (string | undefined)[] =>
    Array.from(root().querySelectorAll('[role="alert"]')).map((item) => item.textContent?.trim());
  const settle = async (): Promise<void> => {
    // The store applies an answer once its promise settles, in a later task than the flush.
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
    fixture.detectChanges();
  };

  async function open(answer: BackupList, hostname = 'localhost'): Promise<void> {
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        provideApi(),
        provideHttpClientTesting(),
        { provide: PAIRING_LOCATION, useValue: { hostname, replace: vi.fn() } },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(DataScreen);
    fixture.detectChanges();
    expect(text()).toContain('Carico i backup…');
    backend.expectOne('/api/v1/backups').flush(answer);
    await settle();
  }

  it('lists the backups with their size, marks a stale one and shows the restore command', async () => {
    await open(LIST);
    const rows = Array.from(root().querySelectorAll('li'));
    expect(rows).toHaveLength(2);
    expect(rows[0]?.textContent).toContain('lyrveil-20261224T090000Z.tar');
    expect(rows[0]?.querySelector('.size')?.textContent).toMatch(/^1,5\sGB$/);
    expect(rows[1]?.querySelector('.size')?.textContent).toMatch(/^12,3\sMB$/);
    expect(rows.map((row) => row.querySelector('ob-pill')?.textContent?.trim())).toEqual([undefined, 'Superato']);
    expect(text()).toContain('può contenere ancora quello che hai eliminato');
    expect(text()).toContain('restano le 14 copie più recenti');
    expect(text()).toContain(
      '.\\scripts\\lyrveil.cmd restore "$env:USERPROFILE\\Documents\\Lyrveil\\backups\\lyrveil-20261224T090000Z.tar"',
    );
    // The newest backup is often not in the Windows folder yet, and the command fails until it is.
    expect(text()).toContain("Un backup fatto dopo l'ultimo avvio non è ancora in quella cartella: prima ferma Lyrveil");
    // A backup is never restored, downloaded or deleted from here (ADR 0089); the other button is for the chats' text.
    expect(Array.from(root().querySelectorAll('button')).map((button) => button.textContent?.trim())).toEqual([
      'Fai un backup adesso',
      'Scarica tutte le chat',
    ]);
    expect(root().querySelectorAll('a[download], a[href*="backups"]')).toHaveLength(0);
  });

  it('makes a backup: the button says it is running and keeps the focus', async () => {
    await open({ ...LIST, items: [] });
    expect(text()).toContain('Ancora nessun backup.');
    makeButton().focus();
    makeButton().click();
    backend.expectOne({ method: 'POST', url: '/api/v1/backups' }).flush({ ...LIST, items: [], running: true });
    await settle();
    expect(makeButton().textContent?.trim()).toBe('Backup in corso…');
    expect(makeButton().getAttribute('aria-disabled')).toBe('true');
    expect(makeButton().disabled).toBe(false);
    expect(root().querySelector('.state')?.textContent).toContain('Intanto puoi continuare a usare Lyrveil.');
    expect(alerts()).toEqual([]);
    fixture.destroy();
  });

  it('says when a backup just made reaches the Windows folder', async () => {
    await open({ ...LIST, items: LIST.items.slice(1) });
    makeButton().click();
    // A backup this small has ended when the start is answered.
    backend.expectOne({ method: 'POST', url: '/api/v1/backups' }).flush(LIST);
    await settle();
    expect(root().querySelector('.state')?.textContent?.trim()).toBe(
      'Backup fatto. Arriva nella cartella di Windows quando fermi o riavvii Lyrveil.',
    );
    expect(makeButton().textContent?.trim()).toBe('Fai un backup adesso');
  });

  it('says why the last backup failed, and the refusal of a new one', async () => {
    await open({ ...LIST, failure: 'disk_full' });
    expect(alerts()).toEqual([
      "L'ultimo backup non è riuscito: non c'è più spazio sul disco. Libera spazio e riprova.",
    ]);
    makeButton().click();
    backend
      .expectOne({ method: 'POST', url: '/api/v1/backups' })
      .flush({ code: 'CONFLICT', detail: 'È già in corso un backup.' }, { status: 409, statusText: 'Conflict' });
    await settle();
    backend.expectOne({ method: 'GET', url: '/api/v1/backups' }).flush({ ...LIST, failure: null });
    await settle();
    expect(alerts()).toEqual(['È già in corso un backup.']);
  });

  it('downloads the text of every chat on the computer, and says why it could not (T-MSG-22)', async () => {
    await open(LIST);
    const names: string[] = [];
    // jsdom has no object URLs and would only log a refused navigation.
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: vi.fn(() => 'blob:test') });
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      names.push(this.download);
    });
    const button = root().querySelector('[aria-labelledby="data-chats-title"] button') as HTMLButtonElement;
    expect(text()).toContain('Il file non è cifrato: chi lo apre può leggere tutto.');

    button.click();
    button.click();
    backend.expectOne('/api/v1/conversations/export?language=it').flush(new Blob(['']), { status: 502, statusText: 'Bad Gateway' });
    // The body of a failed download is a blob, which is read before the failure is known.
    await vi.waitFor(async () => {
      await settle();
      expect(alerts()).toHaveLength(1);
    });
    expect(names).toEqual([]);

    button.click();
    await settle();
    expect(button.textContent?.trim()).toBe('Preparo il file…');
    expect(alerts()).toEqual([]);
    backend.expectOne('/api/v1/conversations/export?language=it').flush(new Blob(['# Le tue chat']), {
      headers: { 'Content-Disposition': 'attachment; filename="lyrveil-chat-20261224.md"' },
    });
    await settle();
    expect(names).toEqual(['lyrveil-chat-20261224.md']);
    expect(text()).toContain('File scaricato.');
    click.mockRestore();
  });

  it('offers a phone no file with every chat, and says where to find one chat (T-MSG-22)', async () => {
    await open(LIST, 'home-pc.local');
    expect(Array.from(root().querySelectorAll('button')).map((button) => button.textContent?.trim())).toEqual(['Fai un backup adesso']);
    expect(text()).toContain('apri la chat e scegli «Scarica la chat» dal menu');
  });
});
