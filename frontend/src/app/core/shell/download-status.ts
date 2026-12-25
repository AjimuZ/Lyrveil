// lyr-download-status: one line in the shell that says how far the download of models is, from any screen.
import { ChangeDetectionStrategy, Component, DestroyRef, computed, effect, inject, untracked } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ModelDownloadsStore } from '../../features/models/model-downloads-store';
import { DownloadState, percentOf } from '../../features/models/model-downloads.model';
import { ObIcon } from '../../shared/ui/icon';
import { TranslatePipe } from '../i18n/translate-pipe';
import { TextKey, Translator } from '../i18n/translator';
import { Announcer } from './announcer';
import { RailTip } from './rail-tip';

/** What the live region says when the download reaches a state. The states before the end of the bytes say nothing. */
const ANNOUNCED: Partial<Record<DownloadState, TextKey>> = {
  paused: 'shell.download.paused',
  interrupted: 'shell.download.interrupted',
  failed: 'shell.download.failed',
  completed: 'models.download.completed',
  cancelled: 'models.download.cancelled',
};

/**
 * Nothing while no download is open. Otherwise a link to **Modelli AI** with what happens in words, the percent and a
 * thin bar: a line above the navigation on phones, a row above the status block in the sidebar, and in the icon rail
 * the percent under an icon, with the words in a tooltip and in the name of the link.
 *
 * The shell shows it on every screen, so it is also the holder that keeps `ModelDownloadsStore` following the events, and
 * the one place that tells a screen reader when the download stops or ends. The state found at the start is no news and is
 * not announced.
 */
@Component({
  selector: 'lyr-download-status',
  imports: [RouterLink, TranslatePipe, ObIcon, RailTip],
  templateUrl: './download-status.html',
  styleUrl: './download-status.scss',
  // The fill of the bar, a percentage the stylesheet hands to `.ob-bar`.
  host: { '[style.--downloaded]': 'filled()', '[class.shown]': 'line() !== null' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DownloadStatus {
  private readonly store = inject(ModelDownloadsStore);
  private readonly translator = inject(Translator);
  private readonly announcer = inject(Announcer);

  protected readonly line = computed(() => {
    const download = this.store.open();
    if (download === null) {
      return null;
    }
    const { state } = download;
    return { text: lineText(state), percent: percentOf(download), stopped: state === 'interrupted' || state === 'failed' };
  });
  protected readonly filled = computed(() => `${this.line()?.percent ?? 0}%`);

  constructor() {
    this.store.acquire();
    inject(DestroyRef).onDestroy(() => this.store.release());

    // External sync: the live region hears each change of state once. Undefined until the first answer of the server.
    let known: DownloadState | null | undefined;
    effect(() => {
      const ready = this.store.profiles() !== null;
      const state = this.store.told()?.state ?? null;
      if (!ready || state === known) {
        return;
      }
      const text = known === undefined || state === null ? undefined : ANNOUNCED[state];
      known = state;
      if (text !== undefined) {
        untracked(() => this.announcer.announce(this.translator.t(text)));
      }
    });
  }
}

function lineText(state: DownloadState): TextKey {
  switch (state) {
    case 'paused':
      return 'shell.download.paused';
    case 'interrupted':
      return 'shell.download.interrupted';
    case 'failed':
      return 'shell.download.failed';
    case 'cancelling':
      return 'models.download.cancelling';
    default:
      return 'shell.download.working';
  }
}
