import { HttpEventType } from '@angular/common/http';
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import type { VoiceTake } from '../../core/audio/wav-encoder';
import { DeliveredVoice, UPLOAD_SILENCE_MS, VoiceOutbox } from './voice-outbox';

const take = (durationMs: number): VoiceTake => ({
  wav: new Blob([`sound of ${durationMs}`], { type: 'audio/wav' }),
  durationMs,
  waveform: [],
});
const answer = { message: { id: 'm1' }, reply: null, job: null };
const refused = { status: 409, statusText: 'Conflict' };

describe('VoiceOutbox (T-VOC-12)', () => {
  let outbox: VoiceOutbox;
  let backend: HttpTestingController;
  let delivered: DeliveredVoice[];

  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting()] });
    outbox = TestBed.inject(VoiceOutbox);
    backend = TestBed.inject(HttpTestingController);
    delivered = [];
    outbox.delivered.subscribe((one) => delivered.push(one));
  });

  afterEach(() => {
    vi.useRealTimers();
    backend.verify();
  });

  /** Lets the promises of an upload settle. */
  const settle = (): Promise<unknown> => vi.advanceTimersByTimeAsync(0);
  const upload = (chat: string): TestRequest => backend.expectOne(`/api/v1/conversations/${chat}/voice-messages`);
  const clientId = (request: TestRequest): string => (request.request.body as FormData).get('client_message_id') as string;
  const states = (): [string, string, number][] =>
    outbox.outgoing().map((item) => [item.conversationId, item.state, item.sent]);

  it('sends the sound with its client id, tells how much has left and hands over the answer', async () => {
    outbox.send('c1', take(2000));
    expect(states()).toEqual([['c1', 'sending', 0]]);
    const request = upload('c1');
    const form = request.request.body as FormData;
    expect([...form.keys()]).toEqual(['client_message_id', 'audio']);
    expect(form.get('client_message_id')).toBe(outbox.outgoing()[0]?.clientMessageId);
    expect(form.get('audio')).toMatchObject({ type: 'audio/wav', name: 'voice.wav' });

    request.event({ type: HttpEventType.UploadProgress, loaded: 30, total: 40 });
    expect(states()).toEqual([['c1', 'sending', 0.75]]);
    request.flush(answer);
    await settle();
    expect(states()).toEqual([]);
    expect(delivered).toEqual([{ conversationId: 'c1', result: answer }]);
  });

  it('sends one at a time in their order, and a failed one waits for its retry without holding up the next', async () => {
    outbox.send('c1', take(2000));
    outbox.send('c2', take(3000));
    const first = upload('c1');
    backend.expectNone('/api/v1/conversations/c2/voice-messages');
    first.flush({ code: 'CONFLICT', detail: 'La coda è piena.' }, refused);
    await settle();
    expect(states()).toEqual([['c1', 'failed', 0], ['c2', 'sending', 0]]);
    expect(outbox.outgoing()[0]?.error?.detail).toBe('La coda è piena.');

    // The retry waits for its turn, asks once however often it is pressed, and is the same message for the server.
    outbox.retry(clientId(first));
    outbox.retry(clientId(first));
    backend.expectNone('/api/v1/conversations/c1/voice-messages');
    upload('c2').flush(answer);
    await settle();
    const second = upload('c1');
    expect(clientId(second)).toBe(clientId(first));
    second.flush(answer);
    await settle();
    expect(outbox.outgoing()).toEqual([]);
    expect(delivered.map((one) => one.conversationId)).toEqual(['c2', 'c1']);
  });

  it('gives up an upload that says nothing for a minute, and not one that is only slow', async () => {
    outbox.send('c1', take(2000));
    const request = upload('c1');
    await vi.advanceTimersByTimeAsync(UPLOAD_SILENCE_MS - 1);
    request.event({ type: HttpEventType.UploadProgress, loaded: 1, total: 4 });
    await vi.advanceTimersByTimeAsync(UPLOAD_SILENCE_MS - 1);
    expect(states()).toEqual([['c1', 'sending', 0.25]]);
    await vi.advanceTimersByTimeAsync(1);
    expect(request.cancelled).toBe(true);
    expect(outbox.outgoing()[0]).toMatchObject({ state: 'failed', error: { code: 'NETWORK' } });
  });

  it('drops only what has failed, and forgets everything of a chat that is deleted', async () => {
    outbox.send('c1', take(2000));
    const request = upload('c1');
    outbox.discard(clientId(request));
    expect(states()).toEqual([['c1', 'sending', 0]]);
    request.error(new ProgressEvent('error'));
    await settle();
    expect(states()).toEqual([['c1', 'failed', 0]]);
    outbox.discard(clientId(request));
    expect(states()).toEqual([]);

    outbox.keep('c1', take(2000));
    outbox.keep('c2', take(3000));
    outbox.send('c1', take(4000));
    outbox.forget('c1');
    expect([[...outbox.drafts().keys()], states()]).toEqual([['c2'], []]);
    // Its upload was on its way: the refusal of a chat that is gone brings nothing back.
    upload('c1').flush({ code: 'NOT_FOUND' }, { status: 404, statusText: 'Not Found' });
    await settle();
    expect(states()).toEqual([]);

    // A recording that was still being prepared when the chat went away.
    outbox.keep('c1', take(2000));
    outbox.send('c1', take(2000));
    expect([[...outbox.drafts().keys()], states()]).toEqual([['c2'], []]);
  });

  it('has the browser ask before it closes the page, only while a recording would be lost', async () => {
    const closes = (): boolean => {
      TestBed.tick();
      return window.dispatchEvent(new Event('beforeunload', { cancelable: true }));
    };
    expect(closes()).toBe(true);
    outbox.keep('c1', take(2000));
    expect(closes()).toBe(false);
    outbox.drop('c1');
    expect(closes()).toBe(true);
    outbox.send('c1', take(2000));
    expect(closes()).toBe(false);
    upload('c1').flush(answer);
    await settle();
    expect(closes()).toBe(true);
  });
});
