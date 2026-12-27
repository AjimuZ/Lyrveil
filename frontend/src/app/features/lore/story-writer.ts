// The question that has the text model propose a story: a description in the user's own words, and the wait for the job.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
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
 * it. The texts are asked in the language of the interface. The text stays with the parent, so that it is still there
 * when a proposal is discarded and this part comes back. A job that is still going when this part goes away is
 * cancelled.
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
  protected readonly follower = inject(JobFollower);

  /** Starts the ids of the field and of its hint. */
  readonly idPrefix = input.required<string>();
  readonly label = input.required<TextKey>();
  readonly hint = input.required<TextKey>();
  /** The words of the button. */
  readonly action = input.required<TextKey>();
  /** The world that the entries are for; null asks for a new world. */
  readonly bookId = input<string | null>(null);
  readonly text = model.required<string>();
  readonly written = output<StoryProposal>();

  protected readonly limit = MAX_DESCRIPTION_CHARS;
  protected readonly blank = computed(() => this.text().trim() === '');

  /** Moves the focus to the description. */
  focusField(): void {
    this.field().nativeElement.focus();
  }

  protected async ask(): Promise<void> {
    if (this.blank() || this.follower.waiting()) {
      return;
    }
    const request = this.api.post<QueuedJob>('/lore/drafts', {
      description: this.text().trim(),
      language: this.translator.language(),
      book_id: this.bookId(),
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
}
