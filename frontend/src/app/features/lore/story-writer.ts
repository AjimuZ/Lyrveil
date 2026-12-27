// The question that has the text model propose a story: a description in the user's own words, and the wait for the job.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  afterNextRender,
  effect,
  inject,
  input,
  model,
  output,
  viewChild,
} from '@angular/core';

import { ApiClient } from '../../core/api/api-client';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { JobFollower, QueuedJob } from '../../core/jobs/job-follower';
import { StoryProposal } from './lore.model';

/** The longest description that the server takes. */
const MAX_DESCRIPTION_CHARS = 2000;

/**
 * Asks for a description, queues the `story_draft` job with it and reports the proposal; the parent shows it and saves
 * it. The text stays with the parent, so that it is still there when a proposal is discarded and this part comes back.
 * A job that is still going when this part goes away is cancelled.
 */
@Component({
  selector: 'lyr-story-writer',
  imports: [TranslatePipe],
  providers: [JobFollower],
  templateUrl: './story-writer.html',
  styleUrl: './story-writer.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class StoryWriter {
  private readonly api = inject(ApiClient);
  private readonly translator = inject(Translator);
  private readonly injector = inject(Injector);
  private readonly field = viewChild.required<ElementRef<HTMLTextAreaElement>>('field');
  private readonly stopButton = viewChild<ElementRef<HTMLButtonElement>>('stopButton');
  protected readonly follower = inject(JobFollower);

  /** Starts the ids of the field and of its hint. */
  readonly idPrefix = input.required<string>();
  readonly label = input.required<TextKey>();
  readonly hint = input.required<TextKey>();
  /** The words of the button. */
  readonly action = input.required<TextKey>();
  /** The route that queues the job, and what it takes beside the description and the language. */
  readonly path = input.required<'/lore/drafts' | '/scenarios/drafts'>();
  readonly details = input.required<Readonly<Record<string, unknown>>>();
  /** The language of the texts; null is the one of the interface. */
  readonly language = input<string | null>(null);
  /** Whether there is something to ask for. */
  readonly askable = input.required<boolean>();
  readonly text = model.required<string>();
  readonly written = output<StoryProposal>();

  protected readonly limit = MAX_DESCRIPTION_CHARS;

  constructor() {
    // The button that asks leaves the page when the wait starts, and **Ferma** when it ends, and each takes the focus
    // with it. A proposal has a place of its own in the parent, which moves the focus there.
    effect(() => {
      if (this.follower.waiting()) {
        this.catchFocus(() => this.stopButton()?.nativeElement.focus());
      } else if (this.follower.failure() !== '') {
        this.catchFocus(() => this.focusField());
      }
    });
  }

  /** Moves the focus to the description. */
  focusField(): void {
    this.field().nativeElement.focus();
  }

  protected async ask(): Promise<void> {
    if (!this.askable() || this.follower.waiting()) {
      return;
    }
    const request = this.api.post<QueuedJob>(this.path(), {
      description: this.text().trim(),
      language: this.language() ?? this.translator.language(),
      ...this.details(),
    });
    const proposal = await this.follower.follow<StoryProposal>(request, 'story.failed');
    if (proposal !== null) {
      this.written.emit(proposal);
    }
  }

  protected stop(): void {
    this.follower.cancel();
    // The button that was pressed goes away with the wait.
    afterNextRender(() => this.focusField(), { injector: this.injector });
  }

  protected write(event: Event): void {
    this.text.set((event.target as HTMLTextAreaElement).value);
  }

  /** Runs `focus` after the next render when nothing holds the focus by then: the user may be writing elsewhere. */
  private catchFocus(focus: () => void): void {
    afterNextRender(
      () => {
        if (document.activeElement === null || document.activeElement === document.body) {
          focus();
        }
      },
      { injector: this.injector },
    );
  }
}
