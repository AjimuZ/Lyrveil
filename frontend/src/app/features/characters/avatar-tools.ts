// Avatar tools shared by the Creator and the profile: upload with preview, crop, variant choice, primary avatar and
// deletion.
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
  effect,
  inject,
  input,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiError, toApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey } from '../../core/i18n/translator';
import { CharacterAsset, CropRect, squareCrop } from './asset.model';
import { CharactersStore } from './characters-store';

/** How often the state of a generation job is read while it waits or runs. */
export const GENERATION_POLL_MS = 1000;

const STAGE_TEXT: Readonly<Record<string, TextKey>> = {
  prompt: 'avatar.generate.prompt',
  render: 'avatar.generate.render',
  persist: 'avatar.generate.persist',
};

/** What the screen shows of an avatar being drawn: the job's status and stage, and its place in the queue. */
interface Generation {
  readonly status: string;
  readonly stage: string;
  readonly position: number;
}

/**
 * Shows the avatars of `characterId` as variants, marks the primary one and offers: choosing a file and seeing it
 * before it is sent, generating an avatar, cropping a variant to a square (saved as a new variant, the original
 * stays), making a variant primary and deleting one. The server is the source of truth: every action is followed by
 * reading the list again. A refused action shows the catalog text of its error code, never raw server text. A drawing that
 * failed because the image model is not there has the link to **Modelli AI**, where it is downloaded.
 *
 * The server never deletes the primary avatar, so that variant has no **Elimina** and a note says to choose another
 * one first. The confirmation says what is lost: an uploaded image or a crop goes for good, a drawn image stays in the
 * gallery, whose files it shares.
 *
 * Generating queues the shared image job and follows it by reading `GET /jobs/{id}` every second (the backend
 * publishes no `job.updated` yet), showing the queue place or the stage that runs. When the job completes the list is
 * read again: the new avatar is the primary one if the character had none, and otherwise a variant to choose. A
 * drawing the store still holds for the character, the one an import queued (ADR 0066) or one started before the
 * screen was left, is followed the same way as soon as the tools open.
 */
@Component({
  selector: 'lyr-avatar-tools',
  imports: [RouterLink, TranslatePipe],
  templateUrl: './avatar-tools.html',
  styleUrl: './avatar-tools.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AvatarTools {
  private readonly store = inject(CharactersStore);
  private readonly injector = inject(Injector);
  private readonly title = viewChild<ElementRef<HTMLElement>>('title');
  private readonly cancelDelete = viewChild<ElementRef<HTMLButtonElement>>('cancelDelete');
  private latestLoad = 0;
  private latestGeneration = 0;
  private pollTimer: ReturnType<typeof setTimeout> | null = null;

  readonly characterId = input.required<string>();

  protected readonly avatars = signal<readonly CharacterAsset[]>([]);
  protected readonly busy = signal(false);
  protected readonly error = signal<ApiError | null>(null);

  /** The avatar being drawn, or null. */
  protected readonly generation = signal<Generation | null>(null);
  /** Why the last generation did not end: the server's Italian reason (possibly empty), or null. */
  protected readonly generationFailure = signal<string | null>(null);
  /** Whether that generation failed because the image model is not there: the reason then has the way to its download. */
  protected readonly modelMissing = signal(false);
  protected readonly generationText = computed<{ readonly key: TextKey; readonly position: number }>(() => {
    const current = this.generation();
    if (current === null || current.status === 'queued') {
      return { key: 'avatar.generate.queued', position: current?.position ?? 0 };
    }
    return { key: STAGE_TEXT[current.stage] ?? 'avatar.generate.render', position: 0 };
  });

  /** The file chosen and not yet sent, with the object URL of its preview. */
  protected readonly pending = signal<{ readonly file: File; readonly previewUrl: string } | null>(null);

  /** The variant being cropped and the three controls that place the square, in percent. */
  protected readonly cropping = signal<CharacterAsset | null>(null);
  protected readonly cropSize = signal(100);
  protected readonly cropX = signal(50);
  protected readonly cropY = signal(50);

  /** The variant whose deletion waits for a confirmation, or null. */
  protected readonly deleting = signal<CharacterAsset | null>(null);
  /** The **Elimina** button that asked for the confirmation, which takes the focus back on **Annulla**. */
  private deleteButton: HTMLElement | null = null;

  protected readonly cropRect = computed<CropRect | null>(() => {
    const asset = this.cropping();
    return asset === null ? null : squareCrop(asset.width, asset.height, this.cropSize(), this.cropX(), this.cropY());
  });

  constructor() {
    // External sync: the list follows the character the screen shows.
    effect(() => {
      const id = this.characterId();
      untracked(() => {
        void this.load(id);
        this.resume(id);
      });
    });
    inject(DestroyRef).onDestroy(() => {
      this.discard();
      this.stopFollowing();
    });
  }

  /** Moves the focus to the title of the tools, for a screen that sends the user here. */
  focusTitle(): void {
    this.title()?.nativeElement.focus();
  }

  /** Queues the drawing of an avatar and follows its job until it ends. One generation runs at a time. */
  protected async generate(): Promise<void> {
    if (this.busy() || this.generation() !== null) {
      return;
    }
    const id = this.characterId();
    this.error.set(null);
    this.generationFailure.set(null);
    this.busy.set(true);
    try {
      const job = await this.store.generateAvatar(id);
      this.generation.set({ status: job.status, stage: 'prompt', position: job.queue_position });
      void this.follow(id, job.id, ++this.latestGeneration);
    } catch (failure) {
      this.error.set(toApiError(failure));
    } finally {
      this.busy.set(false);
    }
  }

  /**
   * Follows the drawing the store holds for character `id`, if any, reading its job at once: a drawing that ended
   * meanwhile only reads the avatars again.
   */
  private resume(id: string): void {
    this.stopFollowing();
    this.generation.set(null);
    this.generationFailure.set(null);
    const jobId = this.store.avatarJob(id);
    if (jobId !== undefined) {
      this.generation.set({ status: 'queued', stage: 'prompt', position: 0 });
      void this.follow(id, jobId, ++this.latestGeneration, false);
    }
  }

  /**
   * Reads the job until it ends, then reads the avatars again and lets the store forget it. A newer generation or a
   * destroyed component stops it first, and the store keeps the job for the next tools that open. The first read waits
   * one poll unless `waitFirst` is false.
   */
  private async follow(id: string, jobId: string, ticket: number, waitFirst = true): Promise<void> {
    try {
      for (let first = true; ; first = false) {
        if (waitFirst || !first) {
          await new Promise<void>((resolve) => {
            this.pollTimer = setTimeout(resolve, GENERATION_POLL_MS);
          });
          if (ticket !== this.latestGeneration) {
            return;
          }
        }
        const job = await this.store.job(jobId);
        if (ticket !== this.latestGeneration) {
          return;
        }
        if (job.status === 'completed') {
          await this.reload();
          break;
        }
        if (job.status === 'failed' || job.status === 'cancelled') {
          this.modelMissing.set(job.error_code === 'MODEL_FILE_MISSING');
          this.generationFailure.set(job.error_detail ?? '');
          break;
        }
        this.generation.set({ status: job.status, stage: job.stage, position: job.queue_position });
      }
    } catch (failure) {
      if (ticket === this.latestGeneration) {
        this.error.set(toApiError(failure));
      }
    }
    if (ticket === this.latestGeneration) {
      this.generation.set(null);
      this.store.forgetAvatarJob(id, jobId);
    }
  }

  private stopFollowing(): void {
    this.latestGeneration += 1;
    if (this.pollTimer !== null) {
      clearTimeout(this.pollTimer);
      this.pollTimer = null;
    }
  }

  protected choose(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.item(0) ?? null;
    this.discard();
    this.error.set(null);
    if (file !== null) {
      this.pending.set({ file, previewUrl: URL.createObjectURL(file) });
    }
    // The same file can be chosen again after a refusal.
    input.value = '';
  }

  protected cancelUpload(): void {
    this.discard();
  }

  protected async upload(): Promise<void> {
    const chosen = this.pending();
    if (chosen === null) {
      return;
    }
    await this.run(async () => {
      await this.store.uploadAvatar(this.characterId(), chosen.file);
      this.discard();
      await this.reload();
    });
  }

  protected startCrop(asset: CharacterAsset): void {
    this.error.set(null);
    this.cropSize.set(100);
    this.cropX.set(50);
    this.cropY.set(50);
    this.cropping.set(asset);
  }

  protected cancelCrop(): void {
    this.cropping.set(null);
  }

  protected async applyCrop(): Promise<void> {
    const asset = this.cropping();
    const rect = this.cropRect();
    if (asset === null || rect === null) {
      return;
    }
    await this.run(async () => {
      await this.store.cropAvatar(this.characterId(), asset.id, rect);
      this.cropping.set(null);
      await this.reload();
    });
  }

  protected async makePrimary(asset: CharacterAsset): Promise<void> {
    this.deleting.set(null);
    await this.run(async () => {
      await this.store.setPrimaryAvatar(this.characterId(), asset.id);
      await this.reload();
    });
  }

  /** Opens the confirmation under the variant and moves the focus to its **Annulla**; a second press closes it. */
  protected askDelete(asset: CharacterAsset, event: Event): void {
    if (this.deleting()?.id === asset.id) {
      this.deleting.set(null);
      return;
    }
    this.error.set(null);
    this.deleteButton = event.currentTarget as HTMLElement;
    this.deleting.set(asset);
    afterNextRender(() => this.cancelDelete()?.nativeElement.focus(), { injector: this.injector });
  }

  protected keep(): void {
    this.deleting.set(null);
    this.deleteButton?.focus();
  }

  /** Tells whether deleting the variant leaves its image in the gallery: a crop has files of its own. */
  protected staysInGallery(asset: CharacterAsset): boolean {
    return asset.source === 'generated' && asset.crop === null;
  }

  /**
   * Deletes the variant, then reads the list again, also after a refusal: another window may have deleted the variant
   * or made it the primary avatar. The buttons that had the focus are gone, so the focus goes to the title.
   */
  protected async remove(asset: CharacterAsset): Promise<void> {
    await this.run(async () => {
      try {
        await this.store.deleteAvatar(this.characterId(), asset.id);
        if (this.cropping()?.id === asset.id) {
          this.cropping.set(null);
        }
      } finally {
        this.deleting.set(null);
        await this.reload();
      }
    });
    this.focusTitle();
  }

  protected numberOf(event: Event): number {
    return Number((event.target as HTMLInputElement).value);
  }

  /** Forgets the chosen file and releases its preview. */
  private discard(): void {
    const chosen = this.pending();
    if (chosen !== null) {
      URL.revokeObjectURL(chosen.previewUrl);
      this.pending.set(null);
    }
  }

  private async run(work: () => Promise<void>): Promise<void> {
    if (this.busy()) {
      return;
    }
    this.busy.set(true);
    this.error.set(null);
    try {
      await work();
    } catch (failure) {
      this.error.set(toApiError(failure));
    } finally {
      this.busy.set(false);
    }
  }

  private async reload(): Promise<void> {
    this.avatars.set(await this.store.avatars(this.characterId()));
  }

  private async load(id: string): Promise<void> {
    const ticket = ++this.latestLoad;
    this.stopFollowing();
    this.generation.set(null);
    this.generationFailure.set(null);
    this.avatars.set([]);
    this.cropping.set(null);
    this.deleting.set(null);
    try {
      const found = await this.store.avatars(id);
      if (ticket === this.latestLoad) {
        this.avatars.set(found);
      }
    } catch (failure) {
      if (ticket === this.latestLoad) {
        this.error.set(toApiError(failure));
      }
    }
  }
}
