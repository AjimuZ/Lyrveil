// The wait for a job of the server's queue: its end, its failures, the reads that get lost and the cancel.
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component, inject } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { ApiClient } from '../api/api-client';
import { provideApi } from '../api/providers';
import { JOB_POLL_MS, JobDetail, JobFollower, MAX_LOST_READS, QueuedJob } from './job-follower';

@Component({ selector: 'lyr-waiting', template: '', providers: [JobFollower] })
class Waiting {
  readonly follower = inject(JobFollower);
}

function job(status: QueuedJob['status'], overrides: Partial<JobDetail> = {}): JobDetail {
  return {
    id: 'j1',
    kind: 'story_draft',
    status,
    queue_position: 1,
    stage: 'run',
    attempt: 1,
    max_attempts: 2,
    error_code: null,
    error_detail: null,
    result: null,
    ...overrides,
  };
}

describe('JobFollower', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<Waiting>;
  let follower: JobFollower;
  /** What each `follow` answered; undefined while it waits. */
  let answers: unknown[];

  /** Lets the answers that have just arrived be handled, without letting a second go by. */
  const arrive = (): Promise<unknown> => vi.advanceTimersByTimeAsync(0);
  const poll = (): Promise<unknown> => vi.advanceTimersByTimeAsync(JOB_POLL_MS);
  const lastAnswer = (): unknown => answers.at(-1);
  const read = (id = 'j1'): TestRequest => backend.expectOne(`/api/v1/jobs/${id}`);

  /** Asks for a job and returns the request that queues it. */
  function ask(): TestRequest {
    const at = answers.push(undefined) - 1;
    void follower
      .follow(TestBed.inject(ApiClient).post<QueuedJob>('/lore/drafts', {}), 'story.failed')
      .then((result) => (answers[at] = result));
    return backend.expectOne('/api/v1/lore/drafts');
  }

  async function queue(id = 'j1'): Promise<void> {
    ask().flush(job('queued', { id, queue_position: 2 }));
    await arrive();
  }

  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({ providers: [provideApi(), provideHttpClientTesting()] });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(Waiting);
    follower = fixture.componentInstance.follower;
    answers = [];
  });

  afterEach(() => {
    backend.verify();
    vi.useRealTimers();
  });

  it('reads the job every second until it completes, and answers its result', async () => {
    const request = ask();
    expect([follower.waiting(), follower.job()]).toEqual([true, null]);
    request.flush(job('queued', { queue_position: 2 }));
    await arrive();
    expect(follower.job()?.queue_position).toBe(2);
    backend.expectNone('/api/v1/jobs/j1');

    await poll();
    read().flush(job('running', { queue_position: 0 }));
    await arrive();
    expect(follower.job()?.status).toBe('running');
    await poll();
    read().flush(job('completed', { result: { name: 'Aldara' } }));
    await arrive();
    expect(lastAnswer()).toEqual({ name: 'Aldara' });
    expect([follower.waiting(), follower.job(), follower.failure()]).toEqual([false, null, '']);

    // A job that ended is not cancelled with its screen.
    fixture.destroy();
  });

  it('says why a job failed, or that the model could not write when the reason was written for the model', async () => {
    const reasons = [
      { error_code: 'INTERNAL', error_detail: 'Mondo non trovato.', said: 'Mondo non trovato.' },
      { error_code: 'STRUCTURED_OUTPUT_INVALID', error_detail: 'Servono almeno 3 voci.', said: 'Il modello non è riuscito' },
      { error_code: 'JOB_INTERRUPTED', error_detail: null, said: 'Il modello non è riuscito' },
    ];
    for (const { said, ...reason } of reasons) {
      await queue();
      expect(follower.failure()).toBe('');
      await poll();
      read().flush(job('failed', reason));
      await arrive();
      expect(lastAnswer()).toBeNull();
      expect(follower.failure()).toContain(said);
      expect(follower.waiting()).toBe(false);
    }
  });

  it('shows the refusal of a request that queued nothing', async () => {
    ask().flush(
      { code: 'CONFLICT', detail: 'Troppe richieste in coda: riprova tra poco.' },
      { status: 409, statusText: 'Conflict' },
    );
    await arrive();
    expect([lastAnswer(), follower.failure()]).toEqual([null, 'Troppe richieste in coda: riprova tra poco.']);
  });

  it('waits through a few reads without an answer, and cancels the job when they go on', async () => {
    await queue();
    for (let lost = 1; lost < MAX_LOST_READS; lost++) {
      await poll();
      read().error(new ProgressEvent('error'));
      await arrive();
    }
    // An answer starts the count again.
    await poll();
    read().flush(job('running'));
    await arrive();
    for (let lost = 1; lost <= MAX_LOST_READS; lost++) {
      expect(follower.waiting()).toBe(true);
      await poll();
      read().error(new ProgressEvent('error'));
      await arrive();
    }
    expect([lastAnswer(), follower.waiting()]).toEqual([null, false]);
    expect(follower.failure()).toContain('Lyrveil non risponde');

    // The cancel is lost too. The next request sends it again, until the server answers.
    backend.expectOne('/api/v1/jobs/j1/cancel').error(new ProgressEvent('error'));
    await arrive();
    await queue('j2');
    backend.expectOne('/api/v1/jobs/j1/cancel').flush(job('cancelled'));
    await poll();
    read('j2').flush(job('completed', { id: 'j2', result: { name: 'Aldara' } }));
    await arrive();
    expect(lastAnswer()).toEqual({ name: 'Aldara' });
    await queue('j3');
    follower.cancel();
    backend.expectOne('/api/v1/jobs/j3/cancel').flush(job('cancelled'));
  });

  it('cancels a job that it cannot read', async () => {
    await queue();
    await poll();
    read().flush({ code: 'INTERNAL', detail: 'Errore interno.' }, { status: 500, statusText: 'Server Error' });
    await arrive();
    expect([lastAnswer(), follower.failure()]).toEqual([null, 'Errore interno.']);
    backend.expectOne('/api/v1/jobs/j1/cancel').flush(job('cancelled'));
  });

  it('gives up at once on a job that the server does not know', async () => {
    await queue();
    await poll();
    read().flush({ code: 'NOT_FOUND', detail: 'Lavoro non trovato.' }, { status: 404, statusText: 'Not Found' });
    await arrive();
    expect([lastAnswer(), follower.failure()]).toEqual([null, 'Lavoro non trovato.']);
  });

  it('cancels a job that waits, also one whose request had not been answered yet', async () => {
    await queue();
    follower.cancel();
    expect(follower.waiting()).toBe(false);
    backend.expectOne('/api/v1/jobs/j1/cancel').flush(job('cancelled'));
    await poll();
    expect([lastAnswer(), follower.failure()]).toEqual([null, '']);

    const late = ask();
    follower.cancel();
    late.flush(job('queued', { id: 'j2' }));
    await arrive();
    // A job that ended meanwhile refuses the cancel, and nobody needs to know.
    backend
      .expectOne('/api/v1/jobs/j2/cancel')
      .flush({ code: 'CONFLICT' }, { status: 409, statusText: 'Conflict' });
    await arrive();
    expect([lastAnswer(), follower.failure()]).toEqual([null, '']);
  });

  it('drops the answer of an earlier job once another is asked for', async () => {
    await queue('j1');
    await poll();
    const old = read('j1');
    await queue('j2');
    backend.expectOne('/api/v1/jobs/j1/cancel').flush(job('cancelled'));
    old.flush(job('completed', { result: { name: 'Vecchio' } }));
    await arrive();
    expect([...answers, follower.job()?.id]).toEqual([null, undefined, 'j2']);
    await poll();
    read('j2').flush(job('completed', { id: 'j2', result: { name: 'Nuovo' } }));
    await arrive();
    expect(lastAnswer()).toEqual({ name: 'Nuovo' });
  });

  it('cancels the job when its component goes away', async () => {
    await queue();
    fixture.destroy();
    backend.expectOne('/api/v1/jobs/j1/cancel').flush(job('cancelled'));
  });
});
