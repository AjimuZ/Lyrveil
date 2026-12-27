// One job of the server's queue, followed from its request to its end by the screen that waits for it.
import { DestroyRef, Injectable, inject, signal } from '@angular/core';
import { Observable, firstValueFrom } from 'rxjs';

import { ApiClient } from '../api/api-client';
import { toApiError } from '../api/api-error';
import { TextKey, Translator } from '../i18n/translator';

/** How often the state of a job is read while it waits or runs. */
export const JOB_POLL_MS = 1000;
/** How many reads in a row may get no answer before the wait ends: a phone that was locked loses one or two. */
export const MAX_LOST_READS = 5;

/** A queued job as the routes that start one answer it; `queue_position` 1 means it runs next. */
export interface QueuedJob {
  readonly id: string;
  readonly kind: string;
  readonly status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
  readonly queue_position: number;
}

/** `GET /jobs/{id}`; `error_detail` is an Italian reason that never holds private text. */
export interface JobDetail<Result = unknown> extends QueuedJob {
  readonly stage: string;
  readonly attempt: number;
  readonly max_attempts: number;
  readonly error_code: string | null;
  readonly error_detail: string | null;
  readonly result: Result | null;
}

const wait = (ms: number): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Follows one job at a time by reading `GET /jobs/{id}` every JOB_POLL_MS. A component provides it, so a job that is
 * still going when the component goes away is cancelled on the server: nobody would read its result.
 */
@Injectable()
export class JobFollower {
  private readonly api = inject(ApiClient);
  private readonly translator = inject(Translator);
  /** Raised whenever a wait ends early, so that an answer still on its way is ignored. */
  private latest = 0;
  /** The jobs whose cancel got no answer. The next cancel, and with it the next request, sends theirs again. */
  private readonly notCancelled = new Set<string>();

  private readonly waitingState = signal(false);
  private readonly jobState = signal<QueuedJob | null>(null);
  private readonly failureState = signal('');

  /** True from the request of a job until it ends. */
  readonly waiting = this.waitingState.asReadonly();
  /** The job as last read, null before the server has queued it. */
  readonly job = this.jobState.asReadonly();
  /** Why the last job gave nothing, or an empty text. */
  readonly failure = this.failureState.asReadonly();

  constructor() {
    inject(DestroyRef).onDestroy(() => this.cancel());
  }

  /**
   * Queues a job with `start` and resolves with its result, or with null when it was cancelled or gave none: `failure`
   * then says why, in the server's words or, when it has none for the user, in those of `failed`. A job that is still
   * followed is cancelled first, and so is one whose wait ends without its result: it would hold back the next one.
   */
  async follow<Result>(start: Observable<QueuedJob>, failed: TextKey): Promise<Result | null> {
    this.cancel();
    const ticket = this.latest;
    this.failureState.set('');
    this.waitingState.set(true);
    try {
      const queued = await firstValueFrom(start);
      if (ticket !== this.latest) {
        this.cancelOnServer(queued.id);
        return null;
      }
      this.jobState.set(queued);
      const ended = await this.ended<Result>(queued.id, ticket);
      if (ended === null || ended.result !== null || ended.status === 'cancelled') {
        return ended?.result ?? null;
      }
      // The detail of an answer that broke its format was written for the model.
      const said = ended.error_code === 'STRUCTURED_OUTPUT_INVALID' ? null : ended.error_detail;
      this.failureState.set(said ?? this.translator.t(failed));
    } catch (failure) {
      if (ticket === this.latest) {
        const error = toApiError(failure);
        this.failureState.set(error.detail ?? this.translator.t(error.textKey));
        const unread = this.jobState();
        if (unread !== null && error.code !== 'NOT_FOUND') {
          this.cancelOnServer(unread.id);
        }
      }
    } finally {
      if (ticket === this.latest) {
        this.waitingState.set(false);
        this.jobState.set(null);
      }
    }
    return null;
  }

  /**
   * Stops waiting and cancels the job on the server, with those whose cancel had no answer. Does nothing when there is
   * no such job.
   */
  cancel(): void {
    const again = [...this.notCancelled];
    this.notCancelled.clear();
    again.forEach((id) => this.cancelOnServer(id));
    const job = this.jobState();
    this.latest += 1;
    this.waitingState.set(false);
    this.jobState.set(null);
    if (job !== null) {
      this.cancelOnServer(job.id);
    }
  }

  /** Reads the job until it ends. Returns null once `ticket` is no longer the latest one. */
  private async ended<Result>(id: string, ticket: number): Promise<JobDetail<Result> | null> {
    let lost = 0;
    for (;;) {
      await wait(JOB_POLL_MS);
      if (ticket !== this.latest) {
        return null;
      }
      try {
        const job = await firstValueFrom(this.api.get<JobDetail<Result>>(`/jobs/${encodeURIComponent(id)}`));
        if (ticket !== this.latest) {
          return null;
        }
        if (job.status !== 'queued' && job.status !== 'running') {
          return job;
        }
        this.jobState.set(job);
        lost = 0;
      } catch (failure) {
        lost += 1;
        if (toApiError(failure).code !== 'NETWORK' || lost >= MAX_LOST_READS) {
          throw failure;
        }
      }
    }
  }

  /** A job that ended in the meantime needs no cancel, so a refusal says nothing to the user. */
  private cancelOnServer(id: string): void {
    this.api.post<unknown>(`/jobs/${encodeURIComponent(id)}/cancel`).subscribe({
      error: (failure: unknown) => {
        if (toApiError(failure).code === 'NETWORK') {
          this.notCancelled.add(id);
        }
      },
    });
  }
}
