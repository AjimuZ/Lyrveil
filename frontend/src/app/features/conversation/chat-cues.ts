// The sounds of the open chat: what the user sends, what comes back and what goes wrong.
import { Injectable, effect, inject, untracked } from '@angular/core';

import { SoundEffects } from '../../core/audio/sound-effects';
import { SoundName } from '../../core/audio/sound-recipes';
import { ConversationStore, isActive, isPhoto } from './conversation-store';
import { ImageProposal, Message, PendingSend } from './conversation.model';

/** When several things happen in one change, the first of these that did is heard. */
const PRIORITY: readonly SoundName[] = ['alert', 'photo', 'received', 'sent'];

/** What the store shows at one moment. */
interface Shown {
  /** Null while the chat loads. */
  readonly chat: string | null;
  /** The chat has more than one character. */
  readonly group: boolean;
  /** Ascending by `seq`. */
  readonly messages: readonly Message[];
  readonly pending: readonly PendingSend[];
  readonly proposal: ImageProposal | null;
  readonly stopping: ReadonlySet<string>;
}

/**
 * Hears the changes of the open chat, and not its events: a reply is news once, whether a live event, a repeated one or
 * a read of the page brought it. What is there when the chat opens is no news, and neither is what changes while it loads:
 * its recordings, which belong to the whole app, are there before it. Nor is an older page, an edit, another version that
 * the user looks at, or what ends because the user stopped it. In a group the first reply to a message of the user is
 * heard for all those that follow it.
 *
 * The conversation screen provides it and creates it. `SoundEffects` decides whether a sound is heard at all.
 */
@Injectable()
export class ChatCues {
  private readonly store = inject(ConversationStore);
  private readonly sounds = inject(SoundEffects);

  private chat: string | null = null;
  /** The highest `seq` seen: a finished message above it came while nobody saw it being written. */
  private newest = 0;
  /** The `seq` of the user's message that has been answered with a sound, in a group. */
  private answered: number | null = null;
  /** The messages seen while they were made, by id, with whether the user has asked to stop them. */
  private readonly making = new Map<string, boolean>();
  /** The state of each message on its way to the server. */
  private sends: ReadonlyMap<string, PendingSend['state']> = new Map();
  private offer: string | null = null;

  constructor() {
    effect(() => {
      const shown: Shown = {
        chat: this.store.conversation()?.id ?? null,
        group: this.store.group().length > 0,
        messages: this.store.messages(),
        pending: this.store.pending(),
        proposal: this.store.proposal(),
        stopping: this.store.stopping(),
      };
      untracked(() => this.follow(shown));
    });
  }

  private follow(shown: Shown): void {
    const opened = shown.chat !== this.chat;
    if (opened) {
      this.chat = shown.chat;
      this.newest = 0;
      this.answered = null;
      this.making.clear();
      this.offer = null;
    }
    const heard = new Set([...this.sent(shown.pending), ...this.came(shown), ...this.offered(shown.proposal)]);
    const first = PRIORITY.find((name) => heard.has(name));
    if (shown.chat !== null && !opened && first !== undefined) {
      this.sounds.play(first);
    }
  }

  /** `sent` for each message that leaves, also when it is tried again, and `alert` for each one that did not arrive. */
  private sent(pending: readonly PendingSend[]): SoundName[] {
    const before = this.sends;
    this.sends = new Map(pending.map((entry) => [entry.clientMessageId, entry.state]));
    return pending
      .filter((entry) => before.get(entry.clientMessageId) !== entry.state)
      .map((entry) => (entry.state === 'sending' ? 'sent' : 'alert'));
  }

  /** What ended since the last change: a reply, a photo, or a failure, which can be the transcript of a recording too. */
  private came(shown: Shown): SoundName[] {
    const before = this.newest;
    const heard: SoundName[] = [];
    let round = 0;
    for (const message of shown.messages) {
      this.newest = Math.max(this.newest, message.seq);
      if (message.author === 'user') {
        round = message.seq;
      }
      if (isActive(message)) {
        if (!this.making.has(message.id) && message.seq <= before) {
          // The user asked for another version of it, and waits for that one.
          this.answered = null;
        }
        this.making.set(message.id, shown.stopping.has(message.id));
        continue;
      }
      const stopped = this.making.get(message.id);
      this.making.delete(message.id);
      const news = stopped === false || (stopped === undefined && message.seq > before);
      if (news && message.author === 'character' && message.status === 'complete') {
        if (isPhoto(message)) {
          heard.push('photo');
        } else if (!shown.group || this.answered !== round) {
          this.answered = round;
          heard.push('received');
        }
      } else if (stopped === false && message.status === 'failed') {
        heard.push('alert');
      }
    }
    return heard;
  }

  /** The offer of a photo, when it comes. */
  private offered(proposal: ImageProposal | null): SoundName[] {
    if (proposal === null || proposal.id === this.offer) {
      return [];
    }
    this.offer = proposal.id;
    return ['received'];
  }
}
