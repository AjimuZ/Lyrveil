import { HttpEventType } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { ApiClient, UploadStep } from './api-client';
import { ApiError } from './api-error';
import type { LiveReport, ReadyReport } from './generated';
import { provideApi } from './providers';

describe('ApiClient with provideApi', () => {
  let client: ApiClient;
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting()] });
    client = TestBed.inject(ApiClient);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    backend.verify();
  });

  it('reads a typed response under the base path and leaves unset query values out', () => {
    let report: LiveReport | undefined;
    client.get<LiveReport>('/health/live', { cursor: null, limit: 50, q: undefined, locked: false }).subscribe((value) => (report = value));
    const request = backend.expectOne((candidate) => candidate.url === '/api/v1/health/live');
    expect(request.request.method).toBe('GET');
    expect(request.request.params.keys()).toEqual(['limit', 'locked']);
    expect(request.request.params.get('limit')).toBe('50');
    request.flush({ status: 'alive' });
    expect(report).toEqual({ status: 'alive' });
  });

  it('repeats a parameter once per item of a list and leaves an empty list out', () => {
    client.get<unknown>('/memories', { status: ['active', 'uncertain'], kind: [] }).subscribe();
    const request = backend.expectOne((candidate) => candidate.url === '/api/v1/memories');
    expect(request.request.params.getAll('status')).toEqual(['active', 'uncertain']);
    expect(request.request.params.has('kind')).toBe(false);
    request.flush({});
  });

  it('sends JSON bodies with the write methods', () => {
    client.post<unknown>('/characters', { name: 'Ada' }).subscribe();
    const created = backend.expectOne('/api/v1/characters');
    expect(created.request.method).toBe('POST');
    expect(created.request.body).toEqual({ name: 'Ada' });
    created.flush({});
    client.post<unknown>('/characters', { name: 'Ada' }, { draft_job_id: 'j1' }).subscribe();
    const drafted = backend.expectOne((request) => request.url === '/api/v1/characters');
    expect(drafted.request.params.get('draft_job_id')).toBe('j1');

    client.patch<unknown>('/settings', { a: 1 }).subscribe();
    expect(backend.expectOne('/api/v1/settings').request.method).toBe('PATCH');
    client.put<unknown>('/scenarios/1', { a: 1 }).subscribe();
    expect(backend.expectOne('/api/v1/scenarios/1').request.method).toBe('PUT');
    client.put<unknown>('/characters/1', { a: 1 }, { base_version: 3 }).subscribe();
    const saved = backend.expectOne((request) => request.url === '/api/v1/characters/1');
    expect(saved.request.params.get('base_version')).toBe('3');
    client.delete<unknown>('/images/1').subscribe();
    expect(backend.expectOne('/api/v1/images/1').request.method).toBe('DELETE');
    client.delete<unknown>('/conversations/1', { delete_images: false }).subscribe();
    const removed = backend.expectOne((request) => request.url === '/api/v1/conversations/1');
    expect(removed.request.method).toBe('DELETE');
    expect(removed.request.params.get('delete_images')).toBe('false');
  });

  it('tells how much of a form has left, then the answer, and maps a refusal as any other request', () => {
    const form = new FormData();
    form.append('client_message_id', 'k1');
    const steps: UploadStep<{ id: string }>[] = [];
    client.upload<{ id: string }>('/conversations/c1/voice-messages', form).subscribe((step) => steps.push(step));
    const request = backend.expectOne('/api/v1/conversations/c1/voice-messages');
    expect([request.request.method, request.request.body, request.request.reportUploadProgress]).toEqual(['POST', form, true]);
    request.event({ type: HttpEventType.UploadProgress, loaded: 25, total: 100 });
    request.event({ type: HttpEventType.UploadProgress, loaded: 60 });
    request.flush({ id: 'm1' });
    expect(steps).toEqual([{ sent: 0.25 }, { sent: 0 }, { answer: { id: 'm1' } }]);

    let failure: unknown;
    client.upload('/conversations/c1/voice-messages', form).subscribe({ error: (error: unknown) => (failure = error) });
    backend
      .expectOne('/api/v1/conversations/c1/voice-messages')
      .flush({ code: 'UNSUPPORTED_MEDIA', detail: 'Serve un file WAV.' }, { status: 415, statusText: 'Unsupported Media Type' });
    expect(failure).toMatchObject({ code: 'UNSUPPORTED_MEDIA', detail: 'Serve un file WAV.' });
  });

  it('sends JSON for a file, and carries the reason of the server when there is none', async () => {
    let answer: Blob | undefined;
    client.postForFile('/characters/c1/voice/preview', { voice: 'F2' }).subscribe((file) => (answer = file));
    const request = backend.expectOne('/api/v1/characters/c1/voice/preview');
    expect([request.request.method, request.request.responseType]).toEqual(['POST', 'blob']);
    expect(request.request.body).toEqual({ voice: 'F2' });
    const sound = new Blob(['RIFF'], { type: 'audio/wav' });
    request.flush(sound);
    expect(answer).toBe(sound);

    let failure: unknown;
    client.postForFile('/characters/c1/voice/preview', {}).subscribe({ error: (error: unknown) => (failure = error) });
    const problem = { code: 'SPEECH_TIMEOUT', detail: 'La voce è occupata o troppo lenta. Riprova tra poco.' };
    backend
      .expectOne('/api/v1/characters/c1/voice/preview')
      .flush(new Blob([JSON.stringify(problem)]), { status: 503, statusText: 'Service Unavailable' });
    await vi.waitFor(() => expect(failure).toBeInstanceOf(ApiError));
    expect((failure as ApiError).detail).toBe(problem.detail);
  });

  it('fails with an ApiError that holds the code of the problem body', () => {
    let failure: unknown;
    client.get<ReadyReport>('/missing').subscribe({ error: (error: unknown) => (failure = error) });
    backend
      .expectOne('/api/v1/missing')
      .flush({ code: 'NOT_FOUND', title: 'Non trovato', status: 404 }, { status: 404, statusText: 'Not Found' });
    expect(failure).toBeInstanceOf(ApiError);
    expect((failure as ApiError).code).toBe('NOT_FOUND');
    expect((failure as ApiError).textKey).toBe('error.notFound');
  });

  it('reads the problem body of a failed download, so its ApiError carries the server detail', async () => {
    let failure: unknown;
    client.download('/characters/c1/export', { format: 'png' }).subscribe({ error: (error: unknown) => (failure = error) });
    const problem = { code: 'CONFLICT', detail: 'Il personaggio non ha un avatar principale.', status: 409 };
    backend
      .expectOne((candidate) => candidate.url === '/api/v1/characters/c1/export')
      .flush(new Blob([JSON.stringify(problem)], { type: 'application/problem+json' }), {
        status: 409,
        statusText: 'Conflict',
      });
    await vi.waitFor(() => expect(failure).toBeInstanceOf(ApiError));
    expect((failure as ApiError).code).toBe('CONFLICT');
    expect((failure as ApiError).detail).toBe('Il personaggio non ha un avatar principale.');
  });

  it('keeps the code of the status for a failed download whose body is not JSON', async () => {
    let failure: unknown;
    client.download('/characters/c1/export').subscribe({ error: (error: unknown) => (failure = error) });
    backend
      .expectOne((candidate) => candidate.url === '/api/v1/characters/c1/export')
      .flush(new Blob(['Not Found']), { status: 404, statusText: 'Not Found' });
    await vi.waitFor(() => expect(failure).toBeInstanceOf(ApiError));
    expect((failure as ApiError).code).toBe('NOT_FOUND');
    expect((failure as ApiError).detail).toBeNull();
  });

  it('fails with NETWORK when the connection breaks', () => {
    let failure: unknown;
    client.get<LiveReport>('/health/live').subscribe({ error: (error: unknown) => (failure = error) });
    backend.expectOne((candidate) => candidate.url === '/api/v1/health/live').error(new ProgressEvent('error'));
    expect((failure as ApiError).code).toBe('NETWORK');
  });
});
