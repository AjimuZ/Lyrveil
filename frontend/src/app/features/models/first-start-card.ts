// lyr-first-start-card: what the chat list shows while a model that every chat needs is not there, with its download.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  OnInit,
  afterNextRender,
  computed,
  effect,
  inject,
  untracked,
  viewChild,
} from '@angular/core';
import { RouterLink } from '@angular/router';

import { sizeText } from '../../core/i18n/size-text';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { focusMainHeading } from '../../core/shell/focus';
import { ObIcon } from '../../shared/ui/icon';
import { IconName } from '../../shared/ui/icon-names';
import { DownloadDialog } from './download-dialog';
import { ModelDownloadsStore } from './model-downloads-store';
import { isWorking, missingBytes, percentOf } from './model-downloads.model';

/** One missing model as the card shows it. */
interface MissingModel {
  readonly id: string;
  readonly name: string;
  readonly icon: IconName;
  readonly purpose: TextKey;
  readonly size: string;
}

/**
 * Nothing when the chosen text model and the chosen image model are there, or while that is not known. Otherwise each
 * one that is missing, what it is for and how much is left to fetch, and one button that asks for their licenses and
 * downloads them one after the other. The realistic model and the optional ones, for the voice and for reading a picture,
 * are never here: they are offered where they are needed.
 *
 * While a download is open the button gives way to a line that says how far it is, that it stands still or that it is
 * about other models, and to the link to **Modelli AI**, which has the commands. The shell holds `ModelDownloadsStore`;
 * the card only asks it to read again when it appears with something to offer, because a PowerShell command fetches
 * models without an event.
 */
@Component({
  selector: 'lyr-first-start-card',
  imports: [RouterLink, TranslatePipe, ObIcon, DownloadDialog],
  templateUrl: './first-start-card.html',
  styleUrl: './first-start-card.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class FirstStartCard implements OnInit {
  protected readonly store = inject(ModelDownloadsStore);
  private readonly translator = inject(Translator);
  private readonly injector = inject(Injector);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
  private readonly title = viewChild<ElementRef<HTMLElement>>('title');
  private readonly dialog = viewChild.required(DownloadDialog);

  protected readonly models = computed<readonly MissingModel[]>(() =>
    this.store.missing().map((model) => ({
      id: model.id,
      name: model.display_name,
      icon: model.kind === 'text' ? 'message-square-text' : 'image',
      purpose: model.kind === 'text' ? 'firstStart.forReplies' : 'firstStart.forImages',
      size: sizeText(missingBytes(model), this.translator.locale()),
    })),
  );
  /** What the open download means for these models, or null when none is open. */
  protected readonly progress = computed<{ readonly text: TextKey; readonly percent: number } | null>(() => {
    const download = this.store.open();
    if (download === null) {
      return null;
    }
    const percent = percentOf(download);
    if (download.state === 'cancelling') {
      return { text: 'models.download.cancelling', percent };
    }
    if (!download.profiles.some((item) => this.models().some((model) => model.id === item.id))) {
      return { text: 'firstStart.others', percent };
    }
    return { text: isWorking(download) ? 'firstStart.working' : 'firstStart.stopped', percent };
  });

  constructor() {
    // External sync: the keyboard focus must not vanish with the card. The effect runs before the template changes.
    effect(() => {
      const gone = this.models().length === 0;
      untracked(() => {
        if (gone && this.host.contains(document.activeElement)) {
          afterNextRender(() => focusMainHeading(), { injector: this.injector });
        }
      });
    });
  }

  ngOnInit(): void {
    if (this.store.missing().length > 0) {
      void this.store.refresh();
    }
  }

  protected download(): void {
    this.dialog().open(this.models().map((model) => model.id));
  }

  /** The button is gone with the start of the download, so the focus goes to the title of the card. */
  protected started(): void {
    afterNextRender(() => this.title()?.nativeElement.focus(), { injector: this.injector });
  }
}
