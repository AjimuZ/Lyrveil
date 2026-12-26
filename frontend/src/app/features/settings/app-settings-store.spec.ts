import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { AppSettingsStore } from './app-settings-store';

const isSettings = (request: { url: string }): boolean => request.url === '/api/v1/settings';

describe('AppSettingsStore', () => {
  let store: AppSettingsStore;
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting()] });
    store = TestBed.inject(AppSettingsStore);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    backend.verify();
  });

  it('reads the settings, with the diagnostic mode off until they arrive', async () => {
    expect(store.loading()).toBe(true);
    expect(store.diagnosticMode()).toBe(false);
    const loaded = store.load();
    backend.expectOne(isSettings).flush({ 'app.diagnostic_mode': true });
    await loaded;
    expect(store.loading()).toBe(false);
    expect(store.settings()).toEqual({ 'app.diagnostic_mode': true });
    expect(store.diagnosticMode()).toBe(true);
  });

  it('reads real time as on until the settings say otherwise, and changes it with PATCH (ADR 0061)', async () => {
    expect(store.realTime()).toBe(true);
    const loaded = store.load();
    backend.expectOne(isSettings).flush({ 'app.diagnostic_mode': false, 'chat.real_time': false });
    await loaded;
    expect(store.realTime()).toBe(false);

    const changed = store.setRealTime(true);
    expect(store.realTime()).toBe(true);
    const patch = backend.expectOne(isSettings);
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ 'chat.real_time': true });
    patch.flush({ 'app.diagnostic_mode': false, 'chat.real_time': true });
    expect(await changed).toBe(true);
    expect(store.realTime()).toBe(true);
  });

  it('reads spontaneous messages as off, with 6 a day, until the settings arrive, and changes each alone (ADR 0086)', async () => {
    expect(store.proactive()).toBe(false);
    expect(store.proactiveDailyCap()).toBe(6);
    const loaded = store.load();
    backend.expectOne(isSettings).flush({ 'proactive.enabled': true, 'proactive.max_per_day_global': 3 });
    await loaded;
    expect(store.proactive()).toBe(true);
    expect(store.proactiveDailyCap()).toBe(3);

    const capped = store.setProactiveDailyCap(2);
    expect(store.proactiveDailyCap()).toBe(2);
    const cap = backend.expectOne(isSettings);
    expect(cap.request.method).toBe('PATCH');
    expect(cap.request.body).toEqual({ 'proactive.max_per_day_global': 2 });
    cap.flush({ 'proactive.enabled': true, 'proactive.max_per_day_global': 2 });
    expect(await capped).toBe(true);

    const stopped = store.setProactive(false);
    const stop = backend.expectOne(isSettings);
    expect(stop.request.body).toEqual({ 'proactive.enabled': false });
    stop.flush({ 'proactive.enabled': false, 'proactive.max_per_day_global': 2 });
    expect(await stopped).toBe(true);
    expect(store.proactive()).toBe(false);
    expect(store.proactiveDailyCap()).toBe(2);
  });

  it('reads photo requests as on until the settings say otherwise, and changes them with PATCH', async () => {
    expect(store.photoRequests()).toBe(true);
    const loaded = store.load();
    backend.expectOne(isSettings).flush({ 'app.diagnostic_mode': false, 'images.auto_detect_requests': false });
    await loaded;
    expect(store.photoRequests()).toBe(false);

    const changed = store.setPhotoRequests(true);
    expect(store.photoRequests()).toBe(true);
    const patch = backend.expectOne(isSettings);
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ 'images.auto_detect_requests': true });
    patch.flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    expect(await changed).toBe(false);
    expect(store.photoRequests()).toBe(false);
  });

  it('reads the photos that characters offer as off until the settings say otherwise, and changes them with PATCH (T-IMG-30)', async () => {
    expect(store.contextualPhotos()).toBe(false);
    let loaded = store.load();
    // An older backend does not send the key.
    backend.expectOne(isSettings).flush({ 'images.auto_detect_requests': true });
    await loaded;
    expect(store.contextualPhotos()).toBe(false);
    loaded = store.load();
    backend.expectOne(isSettings).flush({ 'images.contextual_enabled': true });
    await loaded;
    expect(store.contextualPhotos()).toBe(true);

    const refused = store.setContextualPhotos(false);
    expect(store.contextualPhotos()).toBe(false);
    const patch = backend.expectOne(isSettings);
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ 'images.contextual_enabled': false });
    patch.flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    expect(await refused).toBe(false);
    expect(store.contextualPhotos()).toBe(true);

    const changed = store.setContextualPhotos(false);
    backend.expectOne(isSettings).flush({ 'images.contextual_enabled': false });
    expect(await changed).toBe(true);
    expect(store.contextualPhotos()).toBe(false);
  });

  it('reads the voice messages as on and the voice replies as mirror until the settings say otherwise', async () => {
    expect([store.voiceMessages(), store.voiceReplies()]).toEqual([true, 'mirror']);
    const loaded = store.load();
    backend
      .expectOne(isSettings)
      .flush({ 'app.diagnostic_mode': false, 'voice.enabled': false, 'voice.replies': 'sometimes' });
    await loaded;
    expect([store.voiceMessages(), store.voiceReplies()]).toEqual([false, 'sometimes']);

    const changed = store.setVoiceReplies('never');
    expect(store.voiceReplies()).toBe('never');
    const patch = backend.expectOne(isSettings);
    expect(patch.request.body).toEqual({ 'voice.replies': 'never' });
    patch.flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    expect(await changed).toBe(false);
    expect(store.voiceReplies()).toBe('sometimes');
  });

  it('keeps the previous values and reports a failed read, which the next good read clears', async () => {
    let loaded = store.load();
    backend.expectOne(isSettings).flush({ 'app.diagnostic_mode': true });
    await loaded;

    loaded = store.load();
    backend.expectOne(isSettings).flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
    await loaded;
    expect(store.error()?.code).toBe('INTERNAL');
    expect(store.diagnosticMode()).toBe(true);

    loaded = store.load();
    backend.expectOne(isSettings).flush({ 'app.diagnostic_mode': false });
    await loaded;
    expect(store.error()).toBeNull();
    expect(store.diagnosticMode()).toBe(false);
  });

  it('drops a read that a newer one overtook', async () => {
    const first = store.load();
    const second = store.load();
    const [older, newer] = backend.match(isSettings);
    newer?.flush({ 'app.diagnostic_mode': true });
    older?.flush({ 'app.diagnostic_mode': false });
    await Promise.all([first, second]);
    expect(store.diagnosticMode()).toBe(true);
  });

  it('sends only the changed key with PATCH, shows it while pending, and keeps the server answer', async () => {
    const loaded = store.load();
    backend.expectOne(isSettings).flush({ 'app.diagnostic_mode': false });
    await loaded;

    const changed = store.setDiagnosticMode(true);
    expect(store.saving()).toBe(true);
    expect(store.diagnosticMode()).toBe(true);
    // A second change waits for the first: it is refused without a request.
    expect(await store.setDiagnosticMode(false)).toBe(false);

    const patch = backend.expectOne(isSettings);
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ 'app.diagnostic_mode': true });
    patch.flush({ 'app.diagnostic_mode': true });
    expect(await changed).toBe(true);
    expect(store.saving()).toBe(false);
    expect(store.settings()).toEqual({ 'app.diagnostic_mode': true });
    expect(store.actionError()).toBeNull();
  });

  it('goes back to the stored value and reports why when the server refuses a change', async () => {
    const loaded = store.load();
    backend.expectOne(isSettings).flush({ 'app.diagnostic_mode': false });
    await loaded;

    const changed = store.setDiagnosticMode(true);
    backend.expectOne(isSettings).flush({ code: 'VALIDATION_ERROR' }, { status: 422, statusText: 'Unprocessable' });
    expect(await changed).toBe(false);
    expect(store.diagnosticMode()).toBe(false);
    expect(store.saving()).toBe(false);
    expect(store.actionError()?.status).toBe(422);
  });

  it('does not let a read sent before a change undo it', async () => {
    const loaded = store.load();
    const changed = store.setDiagnosticMode(true);
    const [read, patch] = backend.match(isSettings);
    expect(patch?.request.method).toBe('PATCH');
    patch?.flush({ 'app.diagnostic_mode': true });
    await changed;
    read?.flush({ 'app.diagnostic_mode': false });
    await loaded;
    expect(store.diagnosticMode()).toBe(true);
    expect(store.loading()).toBe(false);
  });
});
