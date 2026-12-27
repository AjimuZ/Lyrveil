// The portraits of a character that is not saved yet (ADR 0109): those drawn for the card in the form, the one the user
// chose, the one being drawn, and an image of the user's own in their place.
import { DestroyRef, Injectable, computed, inject, signal } from '@angular/core';

import { ApiError, toApiError } from '../../core/api/api-error';
import { MAX_LOST_READS } from '../../core/jobs/job-follower';
import { Translator } from '../../core/i18n/translator';
import { Character } from '../chats/chats.model';
import { MAX_UPLOAD_BYTES, UPLOAD_TYPES } from './asset.model';
import { CreatorModel } from './card-form';
import { JobDetail, QueuedJob } from './card.model';
import { CharactersStore } from './characters-store';

/** How often the state of a portrait is read while it waits or is drawn. */
export const PORTRAIT_POLL_MS = 1000;
/** How many portraits of one draft stay to choose from. */
export const MAX_PORTRAITS = 6;
/** The id of the user's own image among the pictures to choose from. The others have the id of their job. */
export const OWN_IMAGE = 'own';

/** A portrait that was drawn: its job, and the look of the form it was asked for (`portraitLook`). */
export interface Portrait {
  readonly jobId: string;
  readonly look: string;
}

/** A portrait that waits or is being drawn. `from` is the draft or portrait that the card was edited from. */
export interface RunningPortrait extends Portrait {
  readonly from: string | null;
}

/** What the browser keeps of the portraits of a draft, oldest first. `chosen` is a job id, `OWN_IMAGE` or null. */
export interface DraftPortraits {
  readonly drawn: readonly Portrait[];
  readonly chosen: string | null;
  readonly running: RunningPortrait | null;
  /** True when the image that the user had chosen went with the page, until another picture is chosen. */
  readonly ownLost: boolean;
}

export const NO_PORTRAITS: DraftPortraits = { drawn: [], chosen: null, running: null, ownLost: false };

/** The job of the portrait being drawn as last read. */
type Progress = Pick<QueuedJob, 'status' | 'queue_position'> & { readonly stage: string };

/**
 * Returns the part of the form that a portrait shows, as text to compare: the age and the look, without the choices that
 * change no portrait (the locks, the wardrobe and the seed).
 */
export function portraitLook(model: CreatorModel): string {
  const look = { ...model.visual, lockedFields: null, outfits: null, seedPolicy: null, baseSeed: null };
  return JSON.stringify([model.identity.age, look]);
}

/**
 * Holds the portraits of the card in the form of the Creator, which provides it. One portrait is drawn at a time, and
 * each has a new seed. The one that ends becomes the chosen one, and the oldest goes when there are more than
 * MAX_PORTRAITS. The server keeps a portrait for 24 hours, and until a character takes it.
 *
 * The user's own image, or the picture of a card of another application, is a file, which the draft in the browser
 * cannot keep: it goes when the page is left, and `ownLost` tells so. The signals are for the screen and its panel to
 * read; only the methods change them.
 */
@Injectable()
export class PortraitDraft {
  private readonly store = inject(CharactersStore);
  private readonly translator = inject(Translator);
  private timer: ReturnType<typeof setTimeout> | undefined;
  /** Raised whenever the wait for a portrait ends early, so that an answer still on its way is ignored. */
  private latest = 0;

  /** What the draft in the browser keeps. The other signals live as long as the page. */
  readonly state = signal<DraftPortraits>(NO_PORTRAITS);
  /** True from the request of a portrait until it ends. */
  readonly busy = signal(false);
  /** The state of the portrait being drawn, null before the server has queued it. */
  readonly progress = signal<Progress | null>(null);
  /** The Italian reason why the last portrait was not drawn, or the file not taken; null when there is none. */
  readonly failure = signal<string | null>(null);
  /** The user's own image with the object URL that shows it. */
  readonly own = signal<{ readonly file: File; readonly url: string } | null>(null);

  /** The look of the chosen portrait; null when none is chosen or the user's own image is. */
  readonly chosenLook = computed(() => {
    const { drawn, chosen } = this.state();
    return drawn.find((portrait) => portrait.jobId === chosen)?.look ?? null;
  });

  constructor() {
    inject(DestroyRef).onDestroy(() => {
      this.stop();
      this.forgetFile();
    });
  }

  /**
   * Asks for the portrait of `card`, whose form shows `look`, and follows it until it ends. `from` is the draft or
   * portrait the card was edited from. Returns the portrait once it was drawn or failed: its job then holds the English
   * tags of the look, which the next request finds by its id. Returns null when it was refused, cancelled or left.
   */
  async draw(card: Record<string, unknown>, look: string, from: string | null): Promise<RunningPortrait | null> {
    if (this.busy()) {
      return null;
    }
    const ticket = ++this.latest;
    this.busy.set(true);
    this.progress.set(null);
    this.failure.set(null);
    let job: QueuedJob;
    try {
      job = await this.store.startPortrait(card, from);
    } catch (failure) {
      if (ticket === this.latest) {
        this.end(reasonOf(failure, this.translator));
      }
      return null;
    }
    if (ticket !== this.latest) {
      // The user cancelled, or left the page, while the request was on its way.
      this.store.discardPortrait(job.id);
      return null;
    }
    this.progress.set({ ...job, stage: '' });
    const running = { jobId: job.id, look, from };
    this.state.update((state) => ({ ...state, running }));
    return this.follow(running, ticket, true);
  }

  /**
   * Takes back what the browser kept, without the portraits that the server no longer has. The user's own image is gone,
   * so the newest portrait takes its place. Call `resume` afterwards for the portrait that was being drawn.
   */
  async restore(kept: DraftPortraits): Promise<void> {
    const present = await Promise.all(kept.drawn.map((portrait) => this.exists(portrait.jobId)));
    const drawn = kept.drawn.filter((_, at) => present[at]);
    const chosen = drawn.some((portrait) => portrait.jobId === kept.chosen) ? kept.chosen : null;
    const lost = kept.chosen !== null && chosen === null;
    this.state.set({
      drawn,
      chosen: lost ? (drawn.at(-1)?.jobId ?? null) : chosen,
      running: kept.running,
      ownLost: kept.ownLost || kept.chosen === OWN_IMAGE,
    });
  }

  /** Follows the portrait that was being drawn when the page was left, if there is one. Returns as `draw` does. */
  async resume(): Promise<RunningPortrait | null> {
    const { running } = this.state();
    if (running === null || this.busy()) {
      return null;
    }
    this.busy.set(true);
    return this.follow(running, ++this.latest, false);
  }

  /** Stops the portrait being drawn. The others stay. */
  cancel(): void {
    const { running } = this.state();
    this.stop();
    this.end(null);
    if (running !== null) {
      this.store.discardPortrait(running.jobId);
    }
  }

  /**
   * Makes `id`, a portrait or `OWN_IMAGE`, the picture the character is saved with. Null, and a picture that is no longer
   * here, choose none.
   */
  choose(id: string | null): void {
    const here = id === OWN_IMAGE ? this.own() !== null : this.state().drawn.some(({ jobId }) => jobId === id);
    this.state.update((state) => ({ ...state, chosen: here ? id : null, ownLost: false }));
  }

  /** Takes the user's own image in place of a portrait. A file that the server would refuse leaves things as they are. */
  takeFile(file: File): void {
    this.failure.set(null);
    if (!UPLOAD_TYPES.includes(file.type)) {
      this.failure.set(this.translator.t('error.unsupportedMedia'));
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      this.failure.set(this.translator.t('error.payloadTooLarge'));
      return;
    }
    this.forgetFile();
    this.own.set({ file, url: URL.createObjectURL(file) });
    this.choose(OWN_IMAGE);
  }

  /** Removes every portrait, here and on the server, and the user's own image. */
  discardAll(): void {
    this.cancel();
    for (const { jobId } of this.state().drawn) {
      this.store.discardPortrait(jobId);
    }
    this.empty();
  }

  /** The portrait that a create should make the avatar, null when the user chose none or an image of their own. */
  chosenJob(): string | null {
    const { chosen } = this.state();
    return chosen === OWN_IMAGE ? null : chosen;
  }

  /**
   * Completes the picture of `character`, just created with `chosenJob`, and removes the portraits it did not take. The
   * user's own image is sent now, because an avatar needs a stored character. When the only portrait is still being
   * drawn, an avatar is asked for in its place, which the next screen follows. The character is saved whatever happens
   * here: a picture that is missing is remembered in the store, for the next screen to say so.
   */
  async handOver(character: Character): Promise<void> {
    const { drawn, chosen, running, ownLost } = this.state();
    const own = this.own();
    this.cancel();
    for (const { jobId } of drawn) {
      if (jobId !== chosen) {
        this.store.discardPortrait(jobId);
      }
    }
    try {
      if (chosen === OWN_IMAGE && own !== null) {
        await this.store.uploadAvatar(character.id, own.file);
      } else if (chosen === null && running !== null) {
        await this.store.generateAvatar(character.id);
      } else if ((chosen !== null || ownLost) && !character.avatar_url) {
        this.store.rememberMissingPicture(character.id);
      }
    } catch {
      this.store.rememberMissingPicture(character.id);
    }
    this.empty();
  }

  private empty(): void {
    this.state.set(NO_PORTRAITS);
    this.failure.set(null);
    this.forgetFile();
  }

  private forgetFile(): void {
    const own = this.own();
    if (own !== null) {
      URL.revokeObjectURL(own.url);
      this.own.set(null);
    }
  }

  private stop(): void {
    this.latest += 1;
    clearTimeout(this.timer);
  }

  /** Ends the wait without a portrait. `reason` is what the user is told, null when there is nothing to say. */
  private end(reason: string | null): void {
    this.state.update((state) => ({ ...state, running: null }));
    this.busy.set(false);
    this.progress.set(null);
    this.failure.set(reason);
  }

  /** Reads the job of `running` until it ends. A portrait that the server no longer has ends the wait without a word. */
  private async follow(running: RunningPortrait, ticket: number, waitFirst: boolean): Promise<RunningPortrait | null> {
    let lost = 0;
    for (let wait = waitFirst; ; wait = true) {
      if (wait) {
        await new Promise<void>((resolve) => {
          this.timer = setTimeout(resolve, PORTRAIT_POLL_MS);
        });
      }
      let job: JobDetail;
      try {
        job = await this.store.job(running.jobId);
      } catch (failure) {
        if (ticket !== this.latest) {
          return null;
        }
        const error = toApiError(failure);
        lost += 1;
        if (error.code === 'NETWORK' && lost < MAX_LOST_READS) {
          continue;
        }
        this.end(error.status === 404 ? null : reasonOf(error, this.translator));
        return null;
      }
      if (ticket !== this.latest) {
        return null;
      }
      lost = 0;
      if (job.status === 'completed') {
        this.add(running);
        return running;
      }
      if (job.status === 'failed') {
        this.end(job.error_detail ?? '');
        return running;
      }
      if (job.status === 'cancelled') {
        this.end(null);
        return null;
      }
      this.progress.set({ status: job.status, stage: job.stage, queue_position: job.queue_position });
    }
  }

  /** Adds a portrait that was drawn and chooses it. Over MAX_PORTRAITS the oldest that is not on show goes. */
  private add({ jobId, look }: RunningPortrait): void {
    const { drawn, chosen } = this.state();
    const surplus =
      drawn.length < MAX_PORTRAITS ? undefined : drawn.find((portrait) => portrait.jobId !== chosen)?.jobId;
    this.state.set({
      drawn: [...drawn.filter((portrait) => portrait.jobId !== surplus), { jobId, look }],
      chosen: jobId,
      running: null,
      ownLost: false,
    });
    this.busy.set(false);
    this.progress.set(null);
    if (surplus !== undefined) {
      this.store.discardPortrait(surplus);
    }
  }

  /** Tells whether the server still has the portrait `jobId`. When it cannot be asked, the portrait stays. */
  private async exists(jobId: string): Promise<boolean> {
    try {
      await this.store.job(jobId);
      return true;
    } catch (failure) {
      return toApiError(failure).status !== 404;
    }
  }
}

function reasonOf(failure: unknown, translator: Translator): string {
  const error: ApiError = toApiError(failure);
  return error.detail ?? translator.t(error.textKey);
}
