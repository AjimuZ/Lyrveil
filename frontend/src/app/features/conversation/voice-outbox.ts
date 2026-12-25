// The recordings that have not reached the server: the one each chat keeps to be heard and sent, and those on their way.
import { Injectable, Injector, computed, inject, signal } from '@angular/core';
import { Observable, Subject, lastValueFrom, tap, throwError, timeout } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { ApiError, toApiError } from '../../core/api/api-error';
import type { VoiceTake } from '../../core/audio/wav-encoder';
import { randomId } from '../../core/random-id';
import { warnBeforeUnload } from '../../core/shell/unload-warning';
import { ChatsStore } from '../chats/chats-store';
import { NoteResult } from './conversation.model';

/** An upload that says nothing for this long has failed: a phone that lost its network can wait for ever. */
export const UPLOAD_SILENCE_MS = 60_000;

/** A recording that was sent and that the server has not confirmed, or whose upload failed and can be tried again. */
export interface OutgoingVoice {
  readonly clientMessageId: string;
  readonly conversationId: string;
  readonly take: VoiceTake;
  readonly state: 'sending' | 'failed';
  /** The share that has left this device, 0 to 1. */
  readonly sent: number;
  /** Why the last attempt failed; null while it is still sending. */
  readonly error: ApiError | null;
  readonly createdAt: string;
}

/** What the server answered for a recording. */
export interface DeliveredVoice {
  readonly conversationId: string;
  readonly result: NoteResult;
}

/**
 * Holds recordings for the whole app and not for one screen, so that leaving a chat loses none: `drafts` has the one
 * that waits in each chat to be heard and sent, and `outgoing` those that were sent, oldest first. They are only in the
 * memory of this page, so while there is one the browser asks before it closes the page.
 *
 * Uploads run one at a time, in the order in which they were sent, because the server numbers the messages as they
 * arrive. A failed one stays with its reason and does not hold up the others. `retry` sends it with the same client id,
 * which the server treats as the same message, so an answer that got lost makes no second one.
 *
 * The recordings of a chat go with it: the chat list tells which chats are deleted (`ChatsStore.removed`). The list does
 * not know this class, which would otherwise be in the initial bundle.
 */
@Injectable({ providedIn: 'root' })
export class VoiceOutbox {
  private readonly api = inject(ApiClient);

  private readonly draftsState = signal<ReadonlyMap<string, VoiceTake>>(new Map());
  private readonly outgoingState = signal<readonly OutgoingVoice[]>([]);
  private readonly deliveredSubject = new Subject<DeliveredVoice>();
  private uploading = false;
  /** The chats deleted in this visit: a recording that ends after its chat has gone is not kept. */
  private readonly gone = new Set<string>();

  /** The recording that waits in each chat, by conversation id. */
  readonly drafts = this.draftsState.asReadonly();
  readonly outgoing = this.outgoingState.asReadonly();
  /** Each recording that the server took. The store of the open chat puts it in the list. */
  readonly delivered: Observable<DeliveredVoice> = this.deliveredSubject.asObservable();

  constructor() {
    const unsent = computed(() => this.draftsState().size > 0 || this.outgoingState().length > 0);
    warnBeforeUnload(unsent, inject(Injector));
    // Both live as long as the app, so there is nothing to unsubscribe.
    inject(ChatsStore).removed.subscribe((conversationId) => this.forget(conversationId));
  }

  /** Keeps `take` as the recording that waits in the chat, in place of the one before. */
  keep(conversationId: string, take: VoiceTake): void {
    if (this.gone.has(conversationId)) {
      return;
    }
    this.draftsState.update((drafts) => new Map(drafts).set(conversationId, take));
  }

  /** Drops the recording that waits in the chat. */
  drop(conversationId: string): void {
    this.draftsState.update((drafts) => new Map([...drafts].filter(([id]) => id !== conversationId)));
  }

  /** Forgets every recording of a chat that no longer exists, and one that comes later. */
  forget(conversationId: string): void {
    this.gone.add(conversationId);
    this.drop(conversationId);
    this.outgoingState.update((list) => list.filter((item) => item.conversationId !== conversationId));
  }

  /** Sends `take` to the chat. */
  send(conversationId: string, take: VoiceTake): void {
    if (this.gone.has(conversationId)) {
      return;
    }
    this.outgoingState.update((list) => [
      ...list,
      {
        clientMessageId: randomId(),
        conversationId,
        take,
        state: 'sending',
        sent: 0,
        error: null,
        createdAt: new Date().toISOString(),
      },
    ]);
    void this.pump();
  }

  /** Sends a failed recording again. Does nothing for one that is on its way. */
  retry(clientMessageId: string): void {
    if (this.outgoingState().some((item) => item.clientMessageId === clientMessageId && item.state === 'failed')) {
      this.change(clientMessageId, { state: 'sending', sent: 0, error: null });
      void this.pump();
    }
  }

  /** Drops a failed recording that the user does not want to send. */
  discard(clientMessageId: string): void {
    this.outgoingState.update((list) =>
      list.filter((item) => item.clientMessageId !== clientMessageId || item.state === 'sending'),
    );
  }

  /** Uploads what waits, one after the other, until nothing does. */
  private async pump(): Promise<void> {
    if (this.uploading) {
      return;
    }
    this.uploading = true;
    try {
      let next = this.next();
      while (next !== undefined) {
        await this.upload(next);
        next = this.next();
      }
    } finally {
      this.uploading = false;
    }
  }

  private next(): OutgoingVoice | undefined {
    return this.outgoingState().find((item) => item.state === 'sending');
  }

  private async upload(item: OutgoingVoice): Promise<void> {
    const form = new FormData();
    form.append('client_message_id', item.clientMessageId);
    form.append('audio', item.take.wav, 'voice.wav');
    try {
      const last = await lastValueFrom(
        this.api.upload<NoteResult>(`/conversations/${encodeURIComponent(item.conversationId)}/voice-messages`, form).pipe(
          timeout({ each: UPLOAD_SILENCE_MS, with: () => throwError(() => new ApiError('NETWORK', 0)) }),
          tap((step) => {
            if ('sent' in step) {
              this.change(item.clientMessageId, { sent: step.sent });
            }
          }),
        ),
      );
      if (!('answer' in last)) {
        throw new ApiError('NETWORK', 0);
      }
      this.outgoingState.update((list) => list.filter((one) => one.clientMessageId !== item.clientMessageId));
      this.deliveredSubject.next({ conversationId: item.conversationId, result: last.answer });
    } catch (failure) {
      this.change(item.clientMessageId, { state: 'failed', error: toApiError(failure) });
    }
  }

  private change(clientMessageId: string, change: Partial<OutgoingVoice>): void {
    this.outgoingState.update((list) =>
      list.map((item) => (item.clientMessageId === clientMessageId ? { ...item, ...change } : item)),
    );
  }
}
