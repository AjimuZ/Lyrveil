import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { BackupList, StoredBackup } from './backups.model';
import { BACKUP_POLL_MS, BackupsStore } from './backups-store';

const backup = (name: string): StoredBackup => ({ name, created_at: '2026-12-24T09:00:00.000Z', bytes: 1024, stale: false });
const list = (items: readonly string[], overrides: Partial<BackupList> = {}): BackupList => ({
  items: items.map(backup),
  running: false,
  failure: null,
  ...overrides,
});

describe('BackupsStore', () => {
  let store: BackupsStore;
  let backend: HttpTestingController;

  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({ providers: [BackupsStore, provideApi(), provideHttpClientTesting()] });
    store = TestBed.inject(BackupsStore);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    vi.useRealTimers();
    backend.verify();
  });

  const read = () => backend.expectOne({ method: 'GET', url: '/api/v1/backups' });
  const start = () => backend.expectOne({ method: 'POST', url: '/api/v1/backups' });
  const settle = () => vi.advanceTimersByTimeAsync(0);

  async function loaded(answer: BackupList): Promise<void> {
    const loading = store.load();
    read().flush(answer);
    await loading;
  }

  it('starts a backup and reads the list until it ends', async () => {
    await loaded(list(['a']));
    expect(store.busy()).toBe(false);

    const making = store.make();
    expect(store.busy()).toBe(true);
    // A second click while the first is on its way asks for nothing.
    await store.make();
    start().flush(list(['a'], { running: true }));
    await making;
    expect(store.busy()).toBe(true);
    expect(store.made()).toBe(false);

    await vi.advanceTimersByTimeAsync(BACKUP_POLL_MS);
    read().flush(list(['a'], { running: true }));
    await vi.advanceTimersByTimeAsync(BACKUP_POLL_MS);
    read().flush(list(['b', 'a']));
    await settle();
    expect(store.busy()).toBe(false);
    expect(store.made()).toBe(true);
    expect(store.list()?.items.map((item) => item.name)).toEqual(['b', 'a']);
    // Nothing is being written any more, so nothing is read any more.
    await vi.advanceTimersByTimeAsync(BACKUP_POLL_MS * 3);
  });

  it('does not say the backup was made when it failed', async () => {
    await loaded(list([]));
    const making = store.make();
    start().flush(list([], { running: true }));
    await making;
    await vi.advanceTimersByTimeAsync(BACKUP_POLL_MS);
    read().flush(list([], { failure: 'disk_full' }));
    await settle();
    expect(store.busy()).toBe(false);
    expect(store.made()).toBe(false);
    expect(store.list()?.failure).toBe('disk_full');
  });

  it('does not say the backup was made when Lyrveil stopped and started again during it', async () => {
    await loaded(list(['a']));
    const making = store.make();
    start().flush(list(['a'], { running: true }));
    await making;
    await vi.advanceTimersByTimeAsync(BACKUP_POLL_MS);
    read().error(new ProgressEvent('error'));
    await settle();
    expect(store.busy()).toBe(true);
    // The server that answers next found what the cut backup left, and reports it as failed (ADR 0089).
    await vi.advanceTimersByTimeAsync(BACKUP_POLL_MS);
    read().flush(list(['a'], { failure: 'failed' }));
    await settle();
    expect(store.busy()).toBe(false);
    expect(store.made()).toBe(false);
    expect(store.list()?.failure).toBe('failed');
  });

  it('shows the refusal and follows the backup that another tab or the daily rule started', async () => {
    await loaded(list(['a']));
    const making = store.make();
    const detail = 'È già in corso un backup. Aspetta che finisca.';
    start().flush({ code: 'CONFLICT', detail }, { status: 409, statusText: 'Conflict' });
    await settle();
    read().flush(list(['a'], { running: true }));
    await making;
    expect(store.actionError()?.detail).toBe(detail);
    expect(store.busy()).toBe(true);

    await vi.advanceTimersByTimeAsync(BACKUP_POLL_MS);
    read().flush(list(['b', 'a']));
    await settle();
    expect(store.busy()).toBe(false);
    expect(store.made(), 'it was not the backup asked here').toBe(false);
  });

  it('drops the reads that a start overtook, begun before it or while it was on its way', async () => {
    const before = store.load();
    const first = read();
    const making = store.make();
    const meanwhile = store.load();
    const second = read();
    start().flush(list([], { running: true }));
    await making;
    first.flush(list([]));
    second.flush(list([]));
    await Promise.all([before, meanwhile]);
    expect(store.busy()).toBe(true);
    expect(store.made()).toBe(false);
    await vi.advanceTimersByTimeAsync(BACKUP_POLL_MS);
    read().flush(list(['a']));
    await settle();
    expect(store.made()).toBe(true);
  });

  it('keeps the list and keeps asking when a read fails during a backup, and stops with the screen', async () => {
    await loaded(list(['a'], { running: true }));
    await vi.advanceTimersByTimeAsync(BACKUP_POLL_MS);
    read().flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Internal Server Error' });
    await settle();
    expect(store.error()).not.toBeNull();
    expect(store.list()?.items).toHaveLength(1);

    await vi.advanceTimersByTimeAsync(BACKUP_POLL_MS);
    read().flush(list(['a'], { running: true }));
    await settle();
    expect(store.error()).toBeNull();
    TestBed.resetTestingModule();
    await vi.advanceTimersByTimeAsync(BACKUP_POLL_MS * 2);
  });
});
