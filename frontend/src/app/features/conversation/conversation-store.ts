// State of one open conversation: its messages, the reply that streams in, sending, stopping, edit, delete, variants
// and paging.
import { DestroyRef, Injectable, computed, inject, signal } from '@angular/core';
import { Observable, Subscription, firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { ApiError, toApiError } from '../../core/api/api-error';
import { DataEventType, EventsSocket, ServerEvent } from '../../core/realtime/events-socket';
import { randomId } from '../../core/random-id';
import { ChatsStore } from '../chats/chats-store';
import {
  ChatMember,
  ChatVoiceReplies,
  Conversation,
  GroupReplyMode,
  everyoneIn,
  groupMembers,
  memberOf,
} from '../chats/chats.model';
import { UnreadTotal } from '../chats/unread-total';
import { ImageProgress, toImageProgress } from './image-request';
import { ProactiveSettings, ProactiveSettingsPatch } from './proactive-settings.model';
import {
  Direction,
  ImageProposal,
  Message,
  MessagePage,
  NoteResult,
  SpokenResult,
  PendingSend,
  RegenerateResult,
  SendResult,
  TurnResult,
  Variant,
  VariantList,
} from './conversation.model';
import { VoiceOutbox } from './voice-outbox';

/** How many messages one page of history holds. */
export const PAGE_SIZE = 50;

/** How many a page holds while history loads back to one message: the most the server gives. */
export const JUMP_PAGE_SIZE = 200;

/** Calls `merge`, which puts older messages in front of the list, exactly once before it returns. */
export type AroundMerge = (merge: () => void) => void;
const mergeOnly: AroundMerge = (merge) => merge();

/** How long the store waits before it asks REST for the newest messages while events cannot be trusted. */
export const CATCH_UP_MS = 2000;

/** A piece of a streaming reply: `offset` counts UTF-16 code units of the text before it. */
interface Delta {
  readonly messageId: string;
  readonly offset: number;
  readonly text: string;
}

/**
 * Returns `text` with the delta that starts at `offset` applied, or null when the delta starts beyond the end of
 * `text`, which means pieces are missing. A delta that overlaps the end adds only its new tail, and one that lies
 * inside `text` changes nothing, so a replay that repeats a delta is harmless.
 */
export function applyDelta(text: string, offset: number, delta: string): string | null {
  if (offset > text.length) {
    return null;
  }
  if (offset + delta.length <= text.length) {
    return text;
  }
  return text + delta.slice(text.length - offset);
}

/** True while the server still produces the message, so its text is not final. */
export function isActive(message: Message): boolean {
  return message.status === 'queued' || message.status === 'streaming';
}

/** True for a message that shows a photo or will. One with a caption is `mixed`, and stays so while it is drawn again. */
export function isPhoto(message: Message): boolean {
  return message.kind === 'image' || message.kind === 'mixed';
}

/** True while the photo of the message is made. */
export function isDrawing(message: Message): boolean {
  return isActive(message) && isPhoto(message);
}

/** A character as a chat calls it: `name` is the first name in a group, and the whole name where it is alone. */
export interface ShownCharacter {
  readonly id: string;
  readonly name: string;
  readonly fullName: string;
  readonly avatarUrl: string | null;
  /** Its number in the chat, from 0, which it keeps when others come and leave; null for one that is not known. */
  readonly place: number | null;
}

const NOBODY: ShownCharacter = { id: '', name: '', fullName: '', avatarUrl: null, place: null };
/** Stands for the name of a character that the chat, as it was read, does not hold: another device just added it. */
const UNKNOWN_NAME = '?';

/** The `label_key`s of `gpu.state` that mean the GPU is busy with an image (docs/gpu-orchestration.md, Labels). */
const IMAGE_WORK_LABELS: ReadonlySet<string> = new Set(['gpu.state.waiting', 'gpu.state.drawing']);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/** Returns the message in an event payload, or null when the payload lacks the fields the screen relies on. */
function toMessage(value: unknown): Message | null {
  if (!isRecord(value)) {
    return null;
  }
  const { id, conversation_id: conversationId, seq, status, content } = value;
  if (typeof id !== 'string' || typeof conversationId !== 'string' || typeof seq !== 'number') {
    return null;
  }
  if (typeof status !== 'string' || typeof content !== 'string') {
    return null;
  }
  return value as unknown as Message;
}

/** Returns the photo offer in `value` while it waits for an answer; null for one that has it and for anything else. */
function toPendingProposal(value: unknown): ImageProposal | null {
  if (!isRecord(value) || value['status'] !== 'pending') {
    return null;
  }
  const { id, conversation_id: conversationId, scene } = value;
  const known = typeof id === 'string' && typeof conversationId === 'string' && typeof scene === 'string';
  return known ? (value as unknown as ImageProposal) : null;
}

/**
 * Holds what one conversation screen shows. Provide it on the screen (`providers: [ConversationStore]`) so each open
 * chat starts clean, and call `open` with the chat's id. Reads are `Readonly` signals; every method is an intent.
 *
 * REST is the source of truth. The store applies the `message.*` events of the socket for speed, and reloads the
 * newest page through REST whenever it cannot trust them: after `resync.required`, while the socket is not open and a
 * reply is still being produced, and while pieces of a streaming reply are missing. That last case is the page
 * reload during streaming: the text REST returns is at most one flush interval behind, so the live pieces that
 * start beyond it wait in `gaps` until a reload brings the text up to them.
 *
 * The list is one run of messages that ends at the newest one: history is only ever added in front of it, page after
 * page, so whatever reads the last message holds however far back the list reaches.
 *
 * `proposal` is the photo that the character offers (ADR 0117). It comes with the chat and with `image.proposed`, and is
 * read again when the events may have a gap and when a changed message, or a photo asked for in words, may have closed it.
 * No event says that an offer has expired, so it is taken from the answer of a read mark too and leaves after a reply.
 *
 * `conversation` is read again after a `conversation.updated` that no change made here explains, after a resync, when a
 * message comes from a character that the group does not hold, and after a new version of a message that was there when a
 * character left.
 *
 * An answer that arrives after `open` was called again for another chat is dropped.
 */
@Injectable()
export class ConversationStore {
  private readonly api = inject(ApiClient);
  private readonly socket = inject(EventsSocket);
  private readonly unreadTotal = inject(UnreadTotal);
  private readonly chats = inject(ChatsStore);
  private readonly outbox = inject(VoiceOutbox);

  private conversationId = '';
  private generation = 0;
  private latestProactiveRead = 0;
  private latestProposalRead = 0;
  /** The highest `seq` already reported to the server as read in this chat. */
  private reportedRead = 0;
  /** How many changes of the open chat made here have no answer yet; its first read counts as one. */
  private changing = 0;
  /** How many `conversation.updated` came meanwhile, less the changes that the server has accepted. */
  private unexplained = 0;
  /** The characters that the chat did not hold and for which it was read again. */
  private readonly askedFor = new Set<string>();
  /** The `seq` that the load of older messages under way must reach, or null when one page is enough. */
  private backTo: number | null = null;
  private subscriptions: Subscription[] = [];
  private inbox: Delta[] = [];
  private gaps = new Map<string, Delta[]>();
  private cancelFrame: (() => void) | null = null;
  private catchUpTimer: ReturnType<typeof setTimeout> | null = null;
  /** The recordings whose second chance was asked for and has no answer yet. */
  private readonly transcribing = new Set<string>();
  /** The messages whose sound was asked for and has no answer yet. */
  private readonly speaking = new Set<string>();

  /** The chat asked for last, also while it loads. */
  private readonly openedState = signal('');
  private readonly conversationState = signal<Conversation | null>(null);
  private readonly messagesState = signal<readonly Message[]>([]);
  private readonly nextBeforeState = signal<number | null>(null);
  private readonly loadingState = signal(true);
  private readonly loadingOlderState = signal(false);
  private readonly errorState = signal<ApiError | null>(null);
  private readonly actionErrorState = signal<ApiError | null>(null);
  private readonly streamsState = signal<Readonly<Record<string, string>>>({});
  private readonly typingState = signal(false);
  /** The character that the last `typing.started` was about. */
  private readonly typistState = signal<string | null>(null);
  /** Whether the reply that is being written, or the last one that was, is a voice message. */
  private readonly recordingState = signal(false);
  private readonly pendingState = signal<readonly PendingSend[]>([]);
  private readonly variantsState = signal<{ readonly messageId: string; readonly items: readonly Variant[] } | null>(null);
  private readonly imageProgressState = signal<Readonly<Record<string, ImageProgress>>>({});
  private readonly noModelState = signal<ReadonlySet<string>>(new Set());
  private readonly proactiveState = signal<ProactiveSettings | null>(null);
  private readonly proposalState = signal<ImageProposal | null>(null);
  private readonly answeringState = signal(false);
  private readonly stoppingState = signal<ReadonlySet<string>>(new Set());
  private readonly askingState = signal<ReadonlySet<string>>(new Set());
  private readonly askedRepliesState = signal<ReadonlySet<string>>(new Set());
  /** Whether the last `gpu.state` reported image work. It is global, so it survives a change of chat. */
  private readonly gpuImageWorkState = signal(false);

  readonly conversation = this.conversationState.asReadonly();
  /** The characters that are in the group, in their order; none in a chat with one character. */
  readonly group = computed(() => groupMembers(this.conversationState()));
  /** Every character that is or was in the chat, those that are there first; none while it loads. */
  readonly everyone = computed<readonly ShownCharacter[]>(() => {
    const chat = this.conversationState();
    if (chat === null) {
      return [];
    }
    const { character_id: id, character_name: name, avatar_url: avatarUrl = null } = chat;
    const group = everyoneIn(chat).map((member, index) => ({
      id: member.character_id,
      name: member.first_name,
      fullName: member.name,
      avatarUrl: member.avatar_url,
      place: member.place ?? index,
    }));
    return group.length > 0 ? group : [{ id, name, fullName: name, avatarUrl, place: 0 }];
  });
  /** Every character that is in the chat, in their order; none while it loads. */
  readonly characters = computed(() => this.everyone().slice(0, Math.max(this.group().length, 1)));
  /** The loaded messages, ascending by `seq`. Text of a reply still being produced is in `streams`. */
  readonly messages = this.messagesState.asReadonly();
  /** True until the first page arrives. */
  readonly loading = this.loadingState.asReadonly();
  readonly loadingOlder = this.loadingOlderState.asReadonly();
  /** Why the conversation could not be opened, or null. */
  readonly error = this.errorState.asReadonly();
  /** The failure of the last edit, delete, regenerate, variant change or page load, or null. */
  readonly actionError = this.actionErrorState.asReadonly();
  /** The text received so far of each reply being produced, by message id. */
  readonly streams = this.streamsState.asReadonly();
  /**
   * What the user sent that the server has not confirmed, or whose send failed, in the order of sending. The texts are
   * this store's; the recordings of the chat are the outbox's, so they are still there after a visit elsewhere.
   */
  readonly pending = computed<readonly PendingSend[]>(() => {
    const opened = this.openedState();
    const voices = this.outbox.outgoing().filter((item) => item.conversationId === opened);
    if (voices.length === 0) {
      return this.pendingState();
    }
    const recordings = voices.map((item) => ({
      clientMessageId: item.clientMessageId,
      content: '',
      voice: { take: item.take, sent: item.sent },
      state: item.state,
      error: item.error,
      createdAt: item.createdAt,
    }));
    return [...this.pendingState(), ...recordings].sort((a, b) => a.createdAt.localeCompare(b.createdAt));
  });
  /** True when older messages exist on the server. */
  readonly hasOlder = computed(() => this.nextBeforeState() !== null);
  /** The last message when a character wrote it: the only one that can be regenerated or have alternatives. */
  readonly latestReply = computed(() => {
    const last = this.messagesState().at(-1);
    return last?.author === 'character' ? last : null;
  });
  /** The `seq` of the newest character message that has finished (0 when none): what reading the chat covers. */
  readonly newestFinishedReply = computed(() =>
    this.messagesState().reduce(
      (latest, m) =>
        m.author === 'character' && (m.status === 'complete' || m.status === 'interrupted') ? Math.max(latest, m.seq) : latest,
      0,
    ),
  );
  /** True while the character is generating: a `typing` event, or a reply the server marks streaming. */
  readonly typing = computed(() => this.typingState() || this.messagesState().some((m) => m.status === 'streaming'));
  /** True while the reply that the character is generating is a voice message: no word of it is shown before its end. */
  readonly recording = computed(() => this.recordingState() && this.typing());
  /** True while the newest reply waits in the queue. A recording of the user is queued too, until it is transcribed. */
  readonly queued = computed(() => this.nextQueued() !== undefined);
  /** The proactive settings of the open chat, or null until `loadProactive` has read them. */
  readonly proactive = this.proactiveState.asReadonly();
  /** The photo that the character offers and that waits for an answer, or null. An archived chat shows none. */
  readonly proposal = computed(() => (this.conversationState()?.status === 'active' ? this.proposalState() : null));
  /** True while the answer to `proposal` is on its way. */
  readonly answering = this.answeringState.asReadonly();
  /** The latest progress of each image being drawn, by message id. It is dropped once the message is final. */
  readonly imageProgress = this.imageProgressState.asReadonly();
  /**
   * The ids of the images that failed because the file of their image model is not in place (`MODEL_FILE_MISSING`).
   * Only the event tells it: after a reload the message says that the image failed, without the reason.
   */
  readonly noModel = this.noModelState.asReadonly();
  /** The ids of the pending messages the user asked to stop, until each one ends or the server refuses. */
  readonly stopping = this.stoppingState.asReadonly();
  /** The characters that the user has just asked to write (`letSpeak`), until the server answers. */
  readonly asking = this.askingState.asReadonly();
  /** The ids of the replies that came from `letSpeak` since the chat was opened. */
  readonly askedReplies = this.askedRepliesState.asReadonly();
  /** True while an image of this chat reports progress, so the header can say the character is drawing. */
  readonly drawing = computed(() => this.drawn() !== undefined);
  /** In a group, the character that `typing`, else `drawing`, else `queued` is about; null when none is true. */
  readonly busyMember = computed<ChatMember | null>(() => {
    const chat = this.conversationState();
    if (this.typing()) {
      const writing = this.messagesState().find((m) => m.status === 'streaming');
      return memberOf(chat, writing?.character_id ?? this.typistState());
    }
    return memberOf(chat, (this.drawn() ?? this.nextQueued())?.character_id);
  });
  /**
   * The ids of queued text replies that wait for image work (T-ORC-13): a reply queued after an image of this chat
   * that is still being made, or any queued reply while `gpu.state` reports image work. The server answers them once
   * the text model is back, so the bubble says so instead of the plain queue note.
   */
  readonly waitingForImage = computed<ReadonlySet<string>>(() => {
    const gpuBusy = this.gpuImageWorkState();
    const ids = new Set<string>();
    let imageBefore = false;
    for (const m of this.messagesState()) {
      if (isDrawing(m)) {
        imageBefore = true;
      } else if (m.author === 'character' && m.kind === 'text' && m.status === 'queued' && (imageBefore || gpuBusy)) {
        ids.add(m.id);
      }
    }
    return ids;
  });
  /** The position among the alternatives of the latest reply, or null when it has none to choose from. */
  readonly alternatives = computed(() => {
    const variants = this.variantsState();
    const reply = this.latestReply();
    if (variants === null || reply === null || variants.messageId !== reply.id || isActive(reply)) {
      return null;
    }
    const index = variants.items.findIndex((variant) => variant.id === reply.active_variant_id);
    return index < 0 ? null : { index, count: variants.items.length };
  });

  /** The image of this chat that reports progress. */
  private readonly drawn = computed(() => {
    const progress = this.imageProgressState();
    return this.messagesState().find((m) => isDrawing(m) && progress[m.id] !== undefined);
  });
  /**
   * True while a message of the chat is still to come: a reply, a photo, or the text of a recording. The server does not
   * change who is in the group until then.
   */
  readonly producing = computed(() => this.messagesState().some(isActive));

  /** The first reply that waits in the queue. */
  private readonly nextQueued = computed(() => this.messagesState().find((m) => m.status === 'queued' && m.author !== 'user'));

  constructor() {
    // `receive` leaves out what belongs to another chat.
    const delivered = this.outbox.delivered.subscribe(({ result }) => this.receiveRound(result));
    inject(DestroyRef).onDestroy(() => {
      delivered.unsubscribe();
      this.dispose();
    });
  }

  /**
   * The character `id` of the chat, also one that has left it. For no id it is the first one, which in a chat with one
   * character answers to every id. An id that a group does not know has no name: nobody else is shown in its place.
   */
  character(id: string | null | undefined): ShownCharacter {
    const everyone = this.everyone();
    if (id === null || id === undefined || everyone.length < 2) {
      return everyone[0] ?? NOBODY;
    }
    const known = everyone.find((character) => character.id === id);
    return known ?? { ...NOBODY, id, name: UNKNOWN_NAME, fullName: UNKNOWN_NAME };
  }

  /** The character that writes or wrote `message`; the first one for a message of the user. */
  characterOf(message: Message): ShownCharacter {
    return this.character(message.character_id);
  }

  /** Whether the character that wrote `message` is in the chat now. One that has left writes no other version of it. */
  authorPresent(message: Message): boolean {
    const { id } = this.characterOf(message);
    return this.characters().some((character) => character.id === id);
  }

  /** Loads the chat and its newest page, connects the socket and starts following events. Safe to call again. */
  async open(conversationId: string): Promise<void> {
    this.reset(conversationId);
    const ticket = this.generation;
    const proposalRead = this.latestProposalRead;
    // An event that comes before the first answer may be about a change that the answer lacks: the chat is read again.
    this.changing = 1;
    this.listen();
    this.socket.connect();
    try {
      const [conversation, page] = await Promise.all([
        firstValueFrom(this.api.get<Conversation>(`/conversations/${conversationId}`)),
        firstValueFrom(this.api.get<MessagePage>(`/conversations/${conversationId}/messages`, { limit: PAGE_SIZE })),
      ]);
      if (ticket !== this.generation) {
        return;
      }
      this.conversationState.set(conversation);
      this.takeProposal(conversation, proposalRead);
      this.mergeNewest(page);
      this.typingState.set(false);
      // Without a reply in progress the answer says nothing about one that has started since it left the server.
      if (conversation.activity === 'typing') {
        this.recordingState.set(conversation.recording === true);
      }
      this.afterChange();
    } catch (failure) {
      if (ticket === this.generation) {
        this.errorState.set(toApiError(failure));
      }
    } finally {
      if (ticket === this.generation) {
        this.loadingState.set(false);
        this.settleChange(false);
      }
    }
  }

  /**
   * Tells the server the user has read the chat up to its newest finished reply, which clears the chat's unread count.
   * Does nothing while nothing new was finished since the last mark, or while the page is hidden (a reply that arrives
   * in a background tab stays unread until the tab is shown). A failed mark is forgotten, so the next call retries it.
   * Never rejects.
   */
  async markRead(): Promise<void> {
    if (typeof document !== 'undefined' && document.visibilityState === 'hidden') {
      return;
    }
    const upTo = this.newestFinishedReply();
    if (upTo <= this.reportedRead) {
      return;
    }
    const ticket = this.generation;
    const before = this.reportedRead;
    const proposalRead = this.latestProposalRead;
    this.reportedRead = upTo;
    try {
      const updated = await firstValueFrom(
        this.api.post<Conversation>(`/conversations/${this.conversationId}/read`, { up_to_seq: upTo }),
      );
      if (ticket === this.generation) {
        this.showChat(updated);
        this.takeProposal(updated, proposalRead);
      }
      // The navigation's total and the list beside the chat (from 900 px) show the count that just cleared.
      this.unreadTotal.changed();
      this.chats.changed();
    } catch {
      if (ticket === this.generation && this.reportedRead === upTo) {
        this.reportedRead = before;
      }
    }
  }

  /** Opens the chat again after a failed first load. */
  retryOpen(): Promise<void> {
    return this.open(this.conversationId);
  }

  /** Reloads the newest page through REST and settles the streaming state against it. Never rejects. */
  async refresh(): Promise<void> {
    const ticket = this.generation;
    // The server knew these, with these numbers, before this read began, so one that the page lacks has been removed.
    const before = new Map(this.messagesState().map((item) => [item.id, item.seq]));
    try {
      const page = await firstValueFrom(
        this.api.get<MessagePage>(`/conversations/${this.conversationId}/messages`, { limit: PAGE_SIZE }),
      );
      if (ticket === this.generation) {
        this.mergeNewest(page, before);
        this.typingState.set(false);
        this.afterChange();
      }
    } catch {
      // The messages on screen stay; the next trigger tries again.
    }
  }

  /** True when the list reaches back to the message numbered `seq`, so it is in the list unless it was deleted. */
  hasLoaded(seq: number): boolean {
    const before = this.nextBeforeState();
    return before === null || before <= seq;
  }

  /**
   * Adds the page of messages before the oldest one loaded, or does nothing while older messages are loading. `around`
   * runs the one change of the list, so the screen can keep the reader's place. Never rejects: a failure sets
   * `actionError`.
   */
  async loadOlder(around: AroundMerge = mergeOnly): Promise<void> {
    if (this.hasOlder() && !this.loadingOlderState()) {
      await this.loadHistory(PAGE_SIZE, around);
    }
  }

  /**
   * Loads older messages until the list reaches back to `seq`, in pages of JUMP_PAGE_SIZE that join it in one change,
   * so a jump over a whole chat draws once. Otherwise as `loadOlder`; the pages before a failed one are kept, and
   * the next call goes on from them.
   *
   * Only the last call counts. During a load, which may be a page asked for by `loadOlder`, a call moves the place
   * where that load ends, and null ends it with the page on its way: nobody waits for the rest any more.
   */
  async loadBackTo(seq: number | null, around: AroundMerge = mergeOnly): Promise<void> {
    this.backTo = seq;
    if (seq !== null && !this.hasLoaded(seq) && !this.loadingOlderState()) {
      this.actionErrorState.set(null);
      await this.loadHistory(JUMP_PAGE_SIZE, around);
    }
  }

  /** Loads one page of `limit` messages before the oldest one loaded, then pages of JUMP_PAGE_SIZE up to `backTo`. */
  private async loadHistory(limit: number, around: AroundMerge): Promise<void> {
    const ticket = this.generation;
    const pages: (readonly Message[])[] = [];
    let before = this.nextBeforeState();
    this.loadingOlderState.set(true);
    try {
      do {
        const page: MessagePage = await firstValueFrom(
          this.api.get<MessagePage>(`/conversations/${this.conversationId}/messages`, {
            before_seq: before,
            limit: pages.length === 0 ? limit : JUMP_PAGE_SIZE,
          }),
        );
        if (ticket !== this.generation) {
          return;
        }
        pages.unshift(page.items);
        before = page.next_before_seq;
      } while (before !== null && this.backTo !== null && before > this.backTo);
    } catch (failure) {
      if (ticket !== this.generation) {
        return;
      }
      this.actionErrorState.set(toApiError(failure));
    }
    this.backTo = null;
    if (pages.length > 0) {
      around(() => {
        this.messagesState.update((list) => {
          // One that moved to the end of the chat after its page was read is in the list already, where it is now.
          const known = new Set(list.map((item) => item.id));
          return [...pages.flat().filter((item) => !known.has(item.id)), ...list];
        });
        this.nextBeforeState.set(before);
      });
    }
    this.loadingOlderState.set(false);
  }

  /**
   * Sends `content` as a new message. It shows at once as pending; a failure keeps it there with the reason, so
   * nothing typed is lost, and `retry` sends it again with the same client id, which the server treats as the same
   * message.
   */
  send(content: string): Promise<void> {
    const entry: PendingSend = {
      clientMessageId: randomId(),
      content,
      state: 'sending',
      error: null,
      createdAt: new Date().toISOString(),
    };
    this.pendingState.update((list) => [...list, entry]);
    return this.transmit(entry);
  }

  /** Sends a failed pending message again. */
  retry(clientMessageId: string): Promise<void> {
    this.outbox.retry(clientMessageId);
    const entry = this.pendingState().find((item) => item.clientMessageId === clientMessageId);
    if (entry === undefined || entry.state !== 'failed') {
      return Promise.resolve();
    }
    const sending: PendingSend = { ...entry, state: 'sending', error: null };
    this.replacePending(sending);
    return this.transmit(sending);
  }

  /** Drops a failed pending message the user does not want to send. */
  discard(clientMessageId: string): void {
    this.outbox.discard(clientMessageId);
    this.pendingState.update((list) => list.filter((item) => item.clientMessageId !== clientMessageId));
  }

  /** Replaces the text of a message with a new `edited` variant. Resolves false and sets `actionError` on failure. */
  edit(message: Message, content: string): Promise<boolean> {
    return this.changeMessage(async () => {
      this.receive(await firstValueFrom(this.api.patch<Message>(`/messages/${message.id}`, { content })));
    });
  }

  /**
   * Saves what the character knows of the user in this chat (a blank note clears it); the server applies it from the
   * next reply. The conversation's persona is not part of the request: it never changes. Resolves false and sets
   * `actionError` on failure, for example when the text describes a minor.
   */
  saveNote(note: string): Promise<boolean> {
    return this.act(() => this.patchChat({ persona_note: note.trim() || null }));
  }

  /**
   * Turns the debug mode of the open chat on or off (`PATCH /conversations/{id}` with `debug_mode`): while it is on, the
   * character goes along with every request of the user; the safety limits stay. The server applies it from the next
   * reply, and `conversation` takes the answer. Resolves false and sets `actionError` on failure.
   */
  setDebugMode(on: boolean): Promise<boolean> {
    return this.act(() => this.patchChat({ debug_mode: on }));
  }

  /**
   * Turns the shared memory of the open chat on or off (`PATCH /conversations/{id}` with `shares_memory`): while it is
   * on, this chat and the others of the same character and persona that have it on read each other's memories (ADR
   * 0079). The server applies it from the next reply, and `conversation` takes the answer. Resolves false and sets
   * `actionError` on failure.
   */
  setSharesMemory(on: boolean): Promise<boolean> {
    return this.act(() => this.patchChat({ shares_memory: on }));
  }

  /**
   * Sets the language of the open chat (`PATCH /conversations/{id}` with `language`): the replies, the reply checks, the
   * memories and the summaries written from now on follow it. `conversation` takes the answer. Resolves false and sets
   * `actionError` on failure.
   */
  setLanguage(language: string): Promise<boolean> {
    return this.act(() => this.patchChat({ language }));
  }

  /**
   * Reads the proactive settings of the open chat into `proactive`. An answer, or a failure, overtaken by another read, by
   * a change or by another chat is dropped. Rejects when they cannot be read.
   */
  async loadProactive(): Promise<void> {
    const ticket = ++this.latestProactiveRead;
    try {
      const settings = await firstValueFrom(
        this.api.get<ProactiveSettings>(`/conversations/${this.conversationId}/proactive`),
      );
      if (ticket === this.latestProactiveRead) {
        this.proactiveState.set(settings);
      }
    } catch (failure) {
      if (ticket === this.latestProactiveRead) {
        throw failure;
      }
    }
  }

  /**
   * Changes the proactive settings of the open chat that `patch` names (docs/scheduler.md, Per-conversation settings).
   * `proactive` and the switch in `conversation` take the answer. Rejects when the server refuses the change, for the
   * caller to say why beside its control; nothing changes then.
   */
  async changeProactive(patch: ProactiveSettingsPatch): Promise<void> {
    const ticket = this.generation;
    const settings = await firstValueFrom(
      this.api.patch<ProactiveSettings>(`/conversations/${this.conversationId}/proactive`, patch),
    );
    if (ticket !== this.generation) {
      return;
    }
    // A read still in flight was sent before this change; its answer must not undo it.
    this.latestProactiveRead += 1;
    this.proactiveState.set(settings);
    this.conversationState.update((chat) => (chat === null ? null : { ...chat, proactive_enabled: settings.enabled }));
  }

  /**
   * Chooses when the character answers by voice in the open chat (`PATCH /conversations/{id}` with `voice_replies`, ADR
   * 0095), from the next reply on. `conversation` takes the answer. Rejects when the server refuses it, for the caller to
   * say why beside its control; nothing changes then.
   */
  setVoiceReplies(replies: ChatVoiceReplies): Promise<void> {
    return this.patchChat({ voice_replies: replies });
  }

  /**
   * Adds a character to the open group (`POST /conversations/{id}/members`), or takes back the removal of one that left
   * it when nobody has written since (ADR 0120). `conversation` takes the answer. Rejects when the server refuses it,
   * for the caller to say why beside its control; nothing changes then.
   */
  addMember(characterId: string): Promise<void> {
    return this.saveChange(
      this.api.post<Conversation>(`/conversations/${this.conversationId}/members`, { character_id: characterId }),
    );
  }

  /** Removes a character from the open group (`DELETE /conversations/{id}/members/{characterId}`); as `addMember`. */
  removeMember(characterId: string): Promise<void> {
    const member = encodeURIComponent(characterId);
    return this.saveChange(this.api.delete<Conversation>(`/conversations/${this.conversationId}/members/${member}`));
  }

  /**
   * Chooses who answers in the open group a message that calls nobody (`PATCH /conversations/{id}`), null for the rule
   * that follows how many characters there are. It counts from the next message; otherwise as `addMember`.
   */
  setReplyMode(mode: GroupReplyMode | null): Promise<void> {
    return this.patchChat({ group_reply_mode: mode });
  }

  /** Chooses whether the characters of the open group can answer each other, null as in `setReplyMode`. */
  setCrossReplies(on: boolean | null): Promise<void> {
    return this.patchChat({ group_cross_replies: on });
  }

  /** The character stops writing first in the open chat. Resolves false and sets `actionError` on failure. */
  stopProactive(): Promise<boolean> {
    return this.act(() => this.changeProactive({ enabled: false }));
  }

  /**
   * Pins or unpins the open chat through `ChatsStore`, which also reloads the list beside it, and keeps `conversation`
   * in step, so the header's menu offers the opposite next time. Resolves false and sets `actionError` to the list's
   * reason on failure.
   */
  togglePin(): Promise<boolean> {
    return this.changeChat(
      (conversation) => this.chats.togglePin(conversation),
      (conversation) => ({ pinned: !conversation.pinned }),
    );
  }

  /** Archives the open chat, or restores it from the archive; otherwise as `togglePin`. */
  toggleArchive(): Promise<boolean> {
    return this.changeChat(
      (conversation) => this.chats.toggleArchive(conversation),
      (conversation) => ({ status: conversation.status === 'archived' ? 'active' : 'archived' }),
    );
  }

  /** Deletes a message. Resolves false and sets `actionError` on failure. */
  remove(message: Message): Promise<boolean> {
    return this.changeMessage(async () => {
      await firstValueFrom(this.api.delete<null>(`/messages/${message.id}`));
      this.dropMessage(message.id);
    });
  }

  /**
   * Asks for another version of the latest reply, with a `direction` for that version only (ADR 0101) when one is given.
   * It streams in as the active variant.
   */
  regenerate(message: Message, direction?: Direction): Promise<boolean> {
    return this.changeMessage(async () => {
      const result = await firstValueFrom(this.api.post<RegenerateResult>(`/messages/${message.id}/regenerate`, direction));
      this.receive(result.message);
    });
  }

  /**
   * Draws the photo of `message` again as another version, with a new seed (`POST /images/{id}/regenerate`). The message
   * loses its photo and shows the progress of the drawing until the new one is ready.
   */
  redraw(message: Message): Promise<boolean> {
    const imageId = message.image_id;
    if (typeof imageId !== 'string') {
      return Promise.resolve(false);
    }
    return this.act(async () => {
      const result = await firstValueFrom(
        this.api.post<RegenerateResult>(`/images/${encodeURIComponent(imageId)}/regenerate`, { keep_seed: false }),
      );
      this.receive(result.message);
    });
  }

  /**
   * Stops the reply or the drawing that `message` waits for (`POST /jobs/{id}/cancel`). Resolves to `stopped` when its
   * job was still queued: the placeholder leaves the chat, or the message shows its earlier version again. Resolves to
   * `stopping` when it was running: the message stays in `stopping` until the server ends it, a reply with the words
   * it had written and a drawing removed. Resolves to null when nothing is left to say.
   *
   * The job may end first. The newest page is then read again, and only a message that is still pending leaves the
   * refusal in `actionError`: otherwise its result is already on screen.
   */
  async stop(message: Message): Promise<'stopped' | 'stopping' | null> {
    const jobId = message.job_id;
    if (typeof jobId !== 'string' || this.stoppingState().has(message.id)) {
      return null;
    }
    const ticket = this.generation;
    this.actionErrorState.set(null);
    this.stoppingState.update((ids) => new Set([...ids, message.id]));
    try {
      const job = await firstValueFrom(
        this.api.post<{ readonly status: string }>(`/jobs/${encodeURIComponent(jobId)}/cancel`),
      );
      if (ticket !== this.generation) {
        return null;
      }
      if (job.status !== 'cancelled') {
        // Its last event can arrive before this answer, and then nothing is left to wait for.
        return this.stoppingState().has(message.id) ? 'stopping' : null;
      }
      // The event says the same, unless the socket is down.
      await this.refresh();
      return 'stopped';
    } catch (failure) {
      if (ticket !== this.generation) {
        return null;
      }
      await this.refresh();
      if (ticket === this.generation && this.stoppingState().has(message.id)) {
        this.stoppingState.update((ids) => new Set([...ids].filter((id) => id !== message.id)));
        this.actionErrorState.set(toApiError(failure));
      }
      return null;
    }
  }

  /**
   * Gives a recording without a text its second chance (`POST /messages/{id}/transcript`): it is transcribed once more,
   * or takes `content`, which the user typed. The server sends it now, so the message moves to the end of the chat, with
   * the reply it waits for. Resolves false and sets `actionError` on failure; false too while the same request is on
   * its way.
   */
  async transcribe(message: Message, content?: string): Promise<boolean> {
    if (this.transcribing.has(message.id)) {
      return false;
    }
    this.transcribing.add(message.id);
    try {
      return await this.act(async () => {
        const result = await firstValueFrom(
          this.api.post<NoteResult>(`/messages/${message.id}/transcript`, content === undefined ? {} : { content }),
        );
        this.receiveRound(result);
      });
    } finally {
      this.transcribing.delete(message.id);
    }
  }

  /**
   * Asks for the sound of the shown version of a message of the character (`POST /messages/{id}/voice`, ADR 0095). The
   * text stays as it is, and `message.updated` tells later that its `voice` is ready or has failed. Resolves false and
   * sets `actionError` on failure; false too while the same request is on its way.
   */
  async speak(message: Message): Promise<boolean> {
    if (this.speaking.has(message.id)) {
      return false;
    }
    this.speaking.add(message.id);
    try {
      return await this.act(async () => {
        const result = await firstValueFrom(this.api.post<SpokenResult>(`/messages/${message.id}/voice`, {}));
        // The event of a sound that was made at once can come before this answer, which would take it back.
        const now = this.messagesState().find((item) => item.id === message.id)?.voice;
        if (now?.id !== result.message.voice?.id || now?.status === 'queued') {
          this.receive(result.message);
        }
      });
    } finally {
      this.speaking.delete(message.id);
    }
  }

  /**
   * Makes a character of the open group write now, without a message of the user (`POST
   * /conversations/{id}/members/{characterId}/speak`, ADR 0120). The reply that waits enters the list; one that the
   * character already owed stays the only one. Resolves false and sets `actionError` on failure; false too while the
   * same request is on its way.
   */
  async letSpeak(characterId: string): Promise<boolean> {
    if (this.askingState().has(characterId)) {
      return false;
    }
    const ticket = this.generation;
    this.askingState.update((ids) => new Set([...ids, characterId]));
    const path = `/conversations/${this.conversationId}/members/${encodeURIComponent(characterId)}/speak`;
    const asked = await this.act(async () => {
      const { reply } = await firstValueFrom(this.api.post<TurnResult>(path, {}));
      if (ticket !== this.generation) {
        return;
      }
      this.askedRepliesState.update((ids) => new Set([...ids, reply.id]));
      // Its events can come before this answer, which would take them back.
      if (!this.messagesState().some((item) => item.id === reply.id)) {
        this.receive(reply);
      }
    });
    if (ticket === this.generation) {
      this.askingState.update((ids) => new Set([...ids].filter((id) => id !== characterId)));
    }
    return asked;
  }

  /**
   * Answers the photo that the character offers (`POST /image-proposals/{id}/accept` or `/reject`). A yes puts the photo
   * that waits to be drawn into the list. Resolves false and sets `actionError` on failure; the offer is then read again,
   * because a full queue leaves it waiting, and one that has expired or was answered elsewhere is gone. False too with no
   * offer, and while an answer is on its way.
   */
  async answerProposal(yes: boolean): Promise<boolean> {
    const proposal = this.proposal();
    if (proposal === null || this.answeringState()) {
      return false;
    }
    const ticket = this.generation;
    const path = `/image-proposals/${encodeURIComponent(proposal.id)}`;
    this.answeringState.set(true);
    const answered = await this.act(async () => {
      if (yes) {
        this.receiveRound(await firstValueFrom(this.api.post<SendResult>(`${path}/accept`, {})));
      } else {
        await firstValueFrom(this.api.post<ImageProposal>(`${path}/reject`, {}));
      }
    });
    if (ticket !== this.generation) {
      return answered;
    }
    if (answered) {
      this.closeProposal(proposal.id);
    } else {
      await this.readChat();
    }
    if (ticket === this.generation) {
      this.answeringState.set(false);
    }
    return answered;
  }

  /** Shows the previous (-1) or next (1) alternative of the latest reply that can be shown. */
  stepAlternative(direction: -1 | 1): Promise<boolean> {
    const reply = this.latestReply();
    const variants = this.variantsState();
    if (reply === null || variants === null || variants.messageId !== reply.id) {
      return Promise.resolve(false);
    }
    const start = variants.items.findIndex((variant) => variant.id === reply.active_variant_id);
    // A variant still streaming cannot be shown (the server answers 409), so the step skips it.
    let index = start + direction;
    while (index >= 0 && index < variants.items.length && variants.items[index]?.status === 'streaming') {
      index += direction;
    }
    const target = variants.items[index];
    if (start < 0 || target === undefined) {
      return Promise.resolve(false);
    }
    return this.changeMessage(async () => {
      this.receive(
        await firstValueFrom(this.api.post<Message>(`/messages/${reply.id}/variants/${target.id}/activate`)),
      );
    });
  }

  clearActionError(): void {
    this.actionErrorState.set(null);
  }

  private async transmit(entry: PendingSend): Promise<void> {
    const ticket = this.generation;
    try {
      const result = await firstValueFrom(
        this.api.post<SendResult>(`/conversations/${this.conversationId}/messages`, {
          client_message_id: entry.clientMessageId,
          content: entry.content,
          intent: 'auto',
        }),
      );
      if (ticket !== this.generation) {
        return;
      }
      this.discard(entry.clientMessageId);
      this.receiveRound(result);
    } catch (failure) {
      if (ticket === this.generation) {
        this.replacePending({ ...entry, state: 'failed', error: toApiError(failure) });
      }
    }
  }

  private replacePending(entry: PendingSend): void {
    this.pendingState.update((list) => list.map((item) => (item.clientMessageId === entry.clientMessageId ? entry : item)));
  }

  /** Changes the open chat with `PATCH /conversations/{id}`; otherwise as `saveChange`. */
  private patchChat(changes: object): Promise<void> {
    return this.saveChange(this.api.patch<Conversation>(`/conversations/${this.conversationId}`, changes));
  }

  /** Sends a change of the open chat and shows the answer, unless another chat was opened meanwhile. */
  private async saveChange(request: Observable<Conversation>): Promise<void> {
    const ticket = this.generation;
    const updated = await this.ownChange(
      () => firstValueFrom(request),
      () => true,
    );
    if (ticket === this.generation) {
      this.showChat(updated);
    }
  }

  /**
   * Runs a change of the open chat made here. The server sends one `conversation.updated` for each change that it accepts,
   * mostly before its answer, so one that comes meanwhile is taken for the event of this change and nothing is read again.
   */
  private async ownChange<T>(work: () => Promise<T>, accepted: (result: T) => boolean): Promise<T> {
    const ticket = this.generation;
    let done = false;
    this.changing += 1;
    try {
      const result = await work();
      done = accepted(result);
      return result;
    } finally {
      if (ticket === this.generation) {
        this.settleChange(done);
      }
    }
  }

  /** Ends what `changing` counts. Once nothing is left, events that no accepted change explains mean a new read. */
  private settleChange(accepted: boolean): void {
    this.changing -= 1;
    this.unexplained -= accepted ? 1 : 0;
    if (this.changing > 0) {
      return;
    }
    const elsewhere = this.unexplained > 0;
    this.unexplained = 0;
    if (elsewhere) {
      void this.readChat();
    }
  }

  /** The server says that the open chat has changed: its settings, its title, or who is in the group. */
  private chatChanged(): void {
    if (this.changing > 0) {
      this.unexplained += 1;
    } else {
      void this.readChat();
    }
  }

  /** Shows `chat`, just read, unless what is on show is newer. The first one of a chat is shown by `open` alone. */
  private showChat(chat: Conversation): void {
    this.conversationState.update((shown) => (shown === null || chat.updated_at < shown.updated_at ? shown : chat));
  }

  /** Runs a list action on the open chat and applies `next` to it, or copies the list's failure into `actionError`. */
  private async changeChat(
    work: (conversation: Conversation) => Promise<boolean>,
    next: (conversation: Conversation) => Partial<Conversation>,
  ): Promise<boolean> {
    const conversation = this.conversationState();
    if (conversation === null) {
      return false;
    }
    const ticket = this.generation;
    this.actionErrorState.set(null);
    const done = await this.ownChange(
      () => work(conversation),
      (result) => result,
    );
    if (ticket === this.generation) {
      if (done) {
        this.conversationState.update((chat) => (chat === null ? null : { ...chat, ...next(conversation) }));
      } else {
        this.actionErrorState.set(this.chats.actionError());
      }
    }
    return done;
  }

  /** Runs a change of a message. It can close the offer that followed the message, so one on screen is read again. */
  private async changeMessage(work: () => Promise<void>): Promise<boolean> {
    const done = await this.act(work);
    if (done && this.proposal() !== null) {
      void this.readChat();
    }
    return done;
  }

  /**
   * Reads the open chat again: who is in it, its settings and its offer. An answer for another chat is dropped, and so is
   * an offer overtaken by another read or by an event. Never rejects: when the chat cannot be read, the one on screen
   * stays. Resolves to whether it was read.
   */
  private async readChat(): Promise<boolean> {
    const ticket = this.generation;
    const proposalRead = ++this.latestProposalRead;
    try {
      const chat = await firstValueFrom(this.api.get<Conversation>(`/conversations/${this.conversationId}`));
      if (ticket === this.generation) {
        this.showChat(chat);
        this.takeProposal(chat, proposalRead);
      }
      return true;
    } catch {
      // The next trigger tries again, and the server refuses an answer to an offer that is gone.
      return false;
    }
  }

  /**
   * Reads the chat again when a message comes from a character that the group on show does not hold: another device has
   * just added it, and the event that says so was lost or comes later. Each character is asked for once.
   */
  private async meetAuthors(): Promise<void> {
    const chat = this.conversationState();
    if (this.group().length === 0) {
      return;
    }
    const strangers = this.messagesState()
      .map((message) => message.character_id)
      .filter((id): id is string => typeof id === 'string' && !this.askedFor.has(id) && memberOf(chat, id) === null);
    if (strangers.length === 0) {
      return;
    }
    const ticket = this.generation;
    for (const id of strangers) {
      this.askedFor.add(id);
    }
    if (!(await this.readChat()) && ticket === this.generation) {
      for (const id of strangers) {
        this.askedFor.delete(id);
      }
    }
  }

  /**
   * Takes the offer from `chat`, read while `latestProposalRead` was `ticket`; one read before a later change is dropped.
   * A chat without the field comes from an older backend and says nothing about offers, so the one on screen stays.
   */
  private takeProposal(chat: Conversation, ticket: number): void {
    if (ticket === this.latestProposalRead && chat.image_proposal !== undefined) {
      this.proposalState.set(toPendingProposal(chat.image_proposal));
    }
  }

  /** Shows the offer that has just come. A read on its way was sent before it, so its answer must not undo it. */
  private showProposal(proposal: ImageProposal | null): void {
    if (proposal?.conversation_id === this.conversationId) {
      this.latestProposalRead += 1;
      this.proposalState.set(proposal);
    }
  }

  /** Takes the offer `id` away; a read on its way must not bring it back. */
  private closeProposal(id: unknown): void {
    this.latestProposalRead += 1;
    this.proposalState.update((proposal) => (proposal?.id === id ? null : proposal));
  }

  private async act(work: () => Promise<void>): Promise<boolean> {
    const ticket = this.generation;
    this.actionErrorState.set(null);
    try {
      await work();
      return true;
    } catch (failure) {
      if (ticket === this.generation) {
        this.actionErrorState.set(toApiError(failure));
      }
      return false;
    }
  }

  private reset(conversationId: string): void {
    this.stopListening();
    this.generation += 1;
    this.conversationId = conversationId;
    this.openedState.set(conversationId);
    this.latestProactiveRead += 1;
    this.latestProposalRead += 1;
    this.reportedRead = 0;
    this.changing = 0;
    this.unexplained = 0;
    this.askedFor.clear();
    this.backTo = null;
    this.inbox = [];
    this.gaps.clear();
    this.conversationState.set(null);
    this.messagesState.set([]);
    this.nextBeforeState.set(null);
    this.loadingState.set(true);
    this.loadingOlderState.set(false);
    this.errorState.set(null);
    this.actionErrorState.set(null);
    this.streamsState.set({});
    this.typingState.set(false);
    this.recordingState.set(false);
    this.typistState.set(null);
    this.pendingState.set([]);
    this.variantsState.set(null);
    this.imageProgressState.set({});
    this.noModelState.set(new Set());
    this.proactiveState.set(null);
    this.proposalState.set(null);
    this.answeringState.set(false);
    this.stoppingState.set(new Set());
    this.askingState.set(new Set());
    this.askedRepliesState.set(new Set());
  }

  private dispose(): void {
    this.stopListening();
    this.generation += 1;
  }

  private stopListening(): void {
    for (const subscription of this.subscriptions) {
      subscription.unsubscribe();
    }
    this.subscriptions = [];
    this.cancelFrame?.();
    this.cancelFrame = null;
    if (this.catchUpTimer !== null) {
      clearTimeout(this.catchUpTimer);
      this.catchUpTimer = null;
    }
  }

  private listen(): void {
    const on = <T extends DataEventType>(type: T, handler: (event: ServerEvent<T>) => void): void => {
      this.subscriptions.push(this.socket.on(type).subscribe(handler));
    };
    const message = (event: ServerEvent) => this.receive(toMessage(event.data['message']));
    on('message.created', message);
    on('message.updated', message);
    on('message.completed', (event) => {
      this.endStream(this.messageId(event.data['message']));
      message(event);
    });
    on('message.failed', (event) => this.markFailed(event.data['message_id'], event.data['error_code']));
    on('message.deleted', (event) => {
      // The payload carries either the id or the whole message (docs/api.md, Event WebSocket).
      const id = event.data['message_id'] ?? this.messageId(event.data['message']);
      if (typeof id === 'string') {
        this.dropMessage(id);
      }
    });
    on('message.delta', (event) => this.queueDelta(event.data));
    on('message.restarted', (event) => this.restart(event.data['message_id']));
    on('image.progress', (event) => this.setImageProgress(event.data));
    on('image.completed', (event) => this.endImage(event.data['message_id']));
    on('image.proposed', (event) => this.showProposal(toPendingProposal(event.data['proposal'])));
    on('image.proposal_closed', (event) => {
      if (event.data['conversation_id'] === this.conversationId) {
        this.closeProposal(event.data['proposal_id']);
      }
    });
    on('conversation.updated', (event) => {
      if (event.data['conversation_id'] === this.conversationId) {
        this.chatChanged();
      }
    });
    on('typing.started', (event) => this.setTyping(event.data, true));
    on('typing.stopped', (event) => this.setTyping(event.data, false));
    on('gpu.state', (event) => {
      const label = event.data['label_key'];
      this.gpuImageWorkState.set(typeof label === 'string' && IMAGE_WORK_LABELS.has(label));
    });
    this.subscriptions.push(
      this.socket.resync$.subscribe(() => {
        void this.refresh();
        void this.readChat();
      }),
    );
  }

  private messageId(value: unknown): string | null {
    return isRecord(value) && typeof value['id'] === 'string' ? value['id'] : null;
  }

  /**
   * Keeps the latest progress of an image of this chat. An event for a message that is already final, or for no
   * message (character mode), changes nothing; one for a message not loaded yet is kept, because the answer of the
   * request can arrive after the first events.
   */
  private setImageProgress(data: Readonly<Record<string, unknown>>): void {
    const id = data['message_id'];
    const progress = toImageProgress(data);
    if (typeof id !== 'string' || progress === null) {
      return;
    }
    const known = this.messagesState().find((item) => item.id === id);
    if (known !== undefined && !isActive(known)) {
      return;
    }
    this.imageProgressState.update((all) => ({ ...all, [id]: progress }));
  }

  /** Forgets the progress of an image whose message is final. */
  private endImage(id: unknown): void {
    if (typeof id === 'string' && this.imageProgressState()[id] !== undefined) {
      this.imageProgressState.set(Object.fromEntries(Object.entries(this.imageProgressState()).filter(([key]) => key !== id)));
    }
  }

  private setTyping(data: Readonly<Record<string, unknown>>, typing: boolean): void {
    if (data['conversation_id'] === this.conversationId) {
      this.typingState.set(typing);
      // The start says it each time: a voice message can turn into a written reply, and the other way round.
      if (typing) {
        const typist = data['character_id'];
        this.recordingState.set(data['recording'] === true);
        this.typistState.set(typeof typist === 'string' ? typist : null);
      }
    }
  }

  /** Puts what a request started into the list: the message of the user and every reply that it waits for. */
  private receiveRound(result: NoteResult): void {
    for (const message of [result.message, result.reply, ...(result.others ?? [])]) {
      this.receive(message);
    }
  }

  /** Puts a message of this chat into the list, in `seq` order, replacing the one with the same id. */
  private receive(message: Message | null): void {
    if (message === null || message.conversation_id !== this.conversationId) {
      return;
    }
    const before = this.messagesState().find((item) => item.id === message.id);
    const known = before !== undefined;
    this.messagesState.update((list) => [...list.filter((item) => item.id !== message.id), message].sort((a, b) => a.seq - b.seq));
    if (!known && message.author === 'character' && isPhoto(message) && this.proposal() !== null && !this.answeringState()) {
      // The words that asked for this photo have answered the offer, or closed it.
      void this.readChat();
    }
    if (message.status !== 'streaming') {
      this.endStream(message.id);
    }
    if (!isActive(message)) {
      this.endImage(message.id);
      if (known && isActive(before)) {
        this.versionEnded(message.seq);
      }
    }
    if (this.variantsState()?.messageId === message.id) {
      this.variantsState.set(null);
    }
    this.afterChange();
  }

  private dropMessage(id: string): void {
    this.messagesState.update((list) => list.filter((item) => item.id !== id));
    this.endStream(id);
    this.endImage(id);
    this.afterChange();
  }

  private markFailed(id: unknown, code: unknown): void {
    if (typeof id !== 'string') {
      return;
    }
    this.noModelState.update((ids) => {
      const next = new Set(ids);
      if (code === 'MODEL_FILE_MISSING') {
        next.add(id);
      } else {
        next.delete(id);
      }
      return next;
    });
    // The failed reply keeps the words that were streamed, which the stored text may not hold yet.
    const streamed = this.streamsState()[id] ?? '';
    const failed = this.messagesState().find((item) => item.id === id);
    this.messagesState.update((list) =>
      list.map((item) =>
        item.id === id
          ? { ...item, status: 'failed' as const, content: streamed.length > item.content.length ? streamed : item.content }
          : item,
      ),
    );
    this.endStream(id);
    this.endImage(id);
    this.typingState.set(false);
    if (failed !== undefined) {
      this.versionEnded(failed.seq);
    }
    this.afterChange();
  }

  /**
   * Reads the chat again when the message `seq` ended and a character had left after it. Nobody can leave while a message
   * is to come, so it was a new version: the character has not read it, the server now says that it left before the
   * message, and no event tells it.
   */
  private versionEnded(seq: number): void {
    if ((this.conversationState()?.past_members ?? []).some((member) => (member.left_seq ?? -1) >= seq)) {
      void this.readChat();
    }
  }

  /** Forgets the live text of a reply once the stored message holds its final text. */
  private endStream(id: string | null): void {
    if (id === null) {
      return;
    }
    this.gaps.delete(id);
    this.inbox = this.inbox.filter((delta) => delta.messageId !== id);
    if (this.streamsState()[id] !== undefined) {
      this.streamsState.set(Object.fromEntries(Object.entries(this.streamsState()).filter(([key]) => key !== id)));
    }
  }

  /** A corrected check stopped the reply: the streamed words are discarded and new deltas start from offset 0. */
  private restart(id: unknown): void {
    if (typeof id !== 'string') {
      return;
    }
    this.gaps.delete(id);
    this.inbox = this.inbox.filter((delta) => delta.messageId !== id);
    this.streamsState.update((streams) => ({ ...streams, [id]: '' }));
  }

  private queueDelta(data: Readonly<Record<string, unknown>>): void {
    const { message_id: messageId, offset, text } = data;
    if (typeof messageId !== 'string' || typeof offset !== 'number' || typeof text !== 'string') {
      return;
    }
    this.inbox.push({ messageId, offset, text });
    if (this.cancelFrame === null) {
      // One render per animation frame however many tokens arrive, so a long reply does not render per token.
      const run = (): void => {
        this.cancelFrame = null;
        this.flushDeltas();
      };
      if (typeof requestAnimationFrame === 'function') {
        const handle = requestAnimationFrame(run);
        this.cancelFrame = () => cancelAnimationFrame(handle);
      } else {
        const handle = setTimeout(run, 16);
        this.cancelFrame = () => clearTimeout(handle);
      }
    }
  }

  private flushDeltas(): void {
    const batch = this.inbox;
    this.inbox = [];
    const streams = { ...this.streamsState() };
    let changed = false;
    for (const delta of batch) {
      const known = streams[delta.messageId] ?? this.messagesState().find((m) => m.id === delta.messageId)?.content ?? '';
      const next = applyDelta(known, delta.offset, delta.text);
      if (next === null) {
        const waiting = this.gaps.get(delta.messageId) ?? [];
        waiting.push(delta);
        this.gaps.set(delta.messageId, waiting);
      } else if (streams[delta.messageId] !== next) {
        streams[delta.messageId] = next;
        changed = true;
      }
    }
    if (changed) {
      this.streamsState.set(streams);
    }
    this.scheduleCatchUp();
  }

  /**
   * Merges the newest page into the list: the messages in the page's `seq` range are replaced by the page's, older
   * ones stay, and newer ones that an event delivered stay. A newer one that is in `before` with the same number was
   * there when the page was asked for, so the server has removed it: a stopped reply, or one whose recording got no
   * text. Then it settles the streaming state against the new text.
   *
   * A message can take a higher number: a reply that waits when a message joins it (ADR 0100), and a recording that gets
   * its second chance (ADR 0094). A page read before that shows it where it was, and that older copy is left out; a page
   * read after it replaces the copy in the list, wherever that one is.
   */
  private mergeNewest(page: MessagePage, before: ReadonlyMap<string, number> = new Map()): void {
    const known = new Map(this.messagesState().map((item) => [item.id, item.seq]));
    const items = page.items.filter((item) => item.seq >= (known.get(item.id) ?? 0));
    const inPage = new Set(items.map((item) => item.id));
    const first = items[0]?.seq ?? 0;
    const last = items.at(-1)?.seq ?? 0;
    const kept = this.messagesState().filter(
      (item) => !inPage.has(item.id) && (item.seq < first || (item.seq > last && before.get(item.id) !== item.seq)),
    );
    const hasOlderLoaded = kept.some((item) => item.seq < first);
    this.messagesState.set([...kept, ...items].sort((a, b) => a.seq - b.seq));
    if (!hasOlderLoaded) {
      this.nextBeforeState.set(page.next_before_seq);
    }
    this.settleStreams();
  }

  /**
   * Brings the live text in line with the stored messages: a reply that ended loses its live text, one that is still
   * produced takes the stored text when that is longer, and the pieces that were waiting for it are applied.
   */
  private settleStreams(): void {
    const byId = new Map(this.messagesState().map((item) => [item.id, item]));
    const streams: Record<string, string> = {};
    for (const [id, text] of Object.entries(this.streamsState())) {
      const message = byId.get(id);
      if (message === undefined) {
        streams[id] = text;
      } else if (isActive(message)) {
        streams[id] = text.length < message.content.length ? message.content : text;
      }
    }
    for (const [id, waiting] of [...this.gaps]) {
      const message = byId.get(id);
      if (message === undefined || !isActive(message)) {
        this.gaps.delete(id);
        continue;
      }
      let text = streams[id] ?? message.content;
      const remaining: Delta[] = [];
      for (const delta of [...waiting].sort((a, b) => a.offset - b.offset)) {
        const next = applyDelta(text, delta.offset, delta.text);
        if (next === null) {
          remaining.push(delta);
        } else {
          text = next;
        }
      }
      streams[id] = text;
      if (remaining.length === 0) {
        this.gaps.delete(id);
      } else {
        this.gaps.set(id, remaining);
      }
    }
    this.streamsState.set(streams);
  }

  private afterChange(): void {
    this.settleStopping();
    void this.meetAuthors();
    void this.syncVariants();
    this.scheduleCatchUp();
  }

  /** Forgets the stop requests of messages that ended or left the chat. */
  private settleStopping(): void {
    const stopping = this.stoppingState();
    if (stopping.size === 0) {
      return;
    }
    const pending = new Set(this.messagesState().filter((item) => isActive(item) && stopping.has(item.id)).map((item) => item.id));
    if (pending.size !== stopping.size) {
      this.stoppingState.set(pending);
    }
  }

  private needsCatchUp(): boolean {
    return this.gaps.size > 0 || (this.socket.state() !== 'open' && this.messagesState().some(isActive));
  }

  private scheduleCatchUp(): void {
    if (this.catchUpTimer !== null || !this.needsCatchUp()) {
      return;
    }
    this.catchUpTimer = setTimeout(() => {
      this.catchUpTimer = null;
      // The socket may have opened, or the missing pieces arrived, while the timer ran.
      if (this.needsCatchUp()) {
        void this.refresh().then(() => this.scheduleCatchUp());
      }
    }, CATCH_UP_MS);
  }

  /** Loads the versions of the latest reply when it has more than one and they are not loaded yet. */
  private async syncVariants(): Promise<void> {
    const reply = this.latestReply();
    if (reply === null || reply.variant_count < 2) {
      if (this.variantsState() !== null) {
        this.variantsState.set(null);
      }
      return;
    }
    const loaded = this.variantsState();
    if (loaded?.messageId === reply.id && loaded.items.length === reply.variant_count) {
      return;
    }
    const ticket = this.generation;
    try {
      const list = await firstValueFrom(this.api.get<VariantList>(`/messages/${reply.id}/variants`));
      if (ticket === this.generation && this.latestReply()?.id === reply.id) {
        this.variantsState.set({ messageId: reply.id, items: list.items });
      }
    } catch {
      // Without the list the alternatives control stays hidden; the next change tries again.
    }
  }
}
