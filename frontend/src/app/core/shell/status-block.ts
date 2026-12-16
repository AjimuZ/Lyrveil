// lyr-status-block: the AI resources in plain words at the foot of the sidebar, or as a cluster in the icon rail.
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  computed,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../i18n/translate-pipe';
import { Translator } from '../i18n/translator';
import { ObIcon } from '../../shared/ui/icon';
import { placePopover } from '../../shared/ui/popover';
import { ResourcesStore } from '../../features/resources/resources-store';
import { RailTip } from './rail-tip';
import { RUNTIME_DOTS, RUNTIME_WORDS, RuntimeState, runtimeStatus, vramInGigabytes } from './runtime-status';
import { RAIL_QUERY, matchesMedia, watchMedia } from './viewport';

/**
 * The section "Stato delle risorse" (ADR 0057, Settings hub and status block). From 1280 px it shows the pill **Tutto
 * in locale** with an information button, then one link to **Risorse AI** with **Testo** and **Immagini** and the
 * runtime state of each in words (`runtimeStatus`: Pronto, Si avvia…, In pausa, Non risponde, Non disponibile) beside
 * its dot, and **Scheda video** with the memory bar and "5,2 di 12 GB". From 640 to 1279 px the rail shows a cluster:
 * the two dots and the information mark in one link to Risorse AI, with the same facts in a tooltip. The full link is
 * named by its own text after a hidden "Risorse AI: tutto in locale." (so the name contains the visible label, WCAG
 * 2.5.3); the cluster, which shows no words, carries the same summary as its `aria-label`. The active text model's and
 * the card's names show only as `title` tooltips. No region or meter name of the Risorse AI screen is reused here.
 *
 * Under 640 px the shell hides the block, so it holds `ResourcesStore` (its read, `gpu.state` and poll) only while the
 * viewport is at least 640 px wide, and releases it when the viewport narrows or the block goes.
 */
@Component({
  selector: 'lyr-status-block',
  imports: [RouterLink, TranslatePipe, ObIcon, RailTip],
  templateUrl: './status-block.html',
  styleUrl: './status-block.scss',
  host: { '[style.--vram-used]': 'vramPercent()' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class StatusBlock {
  private readonly resources = inject(ResourcesStore);
  private readonly translator = inject(Translator);
  private readonly info = viewChild<ElementRef<HTMLElement>>('info');
  private readonly infoPanel = viewChild<ElementRef<HTMLElement>>('infoPanel');
  private holding = false;

  protected readonly infoOpen = signal(false);
  protected readonly status = computed(() => runtimeStatus(this.resources.gpuState()));
  protected readonly vram = computed(() => vramInGigabytes(this.resources.snapshot()?.vram, this.translator.locale()));
  /** The fill of the memory bar, a percentage the stylesheet hands to `.ob-bar` as `--value`; 0 % while unknown. */
  protected readonly vramPercent = computed(() => {
    const vram = this.resources.snapshot()?.vram;
    if (vram === null || vram === undefined || !(vram.total_mib > 0)) {
      return '0%';
    }
    return `${Math.min(100, Math.max(0, (vram.used_mib / vram.total_mib) * 100)).toFixed(1)}%`;
  });
  protected readonly vramText = computed(() => {
    const vram = this.vram();
    return vram === null
      ? this.translator.t('resources.unknown')
      : this.translator.t('settings.resources.vramAmount', { used: vram.used, total: vram.total });
  });
  protected readonly textModel = computed(() => this.resources.snapshot()?.model?.display_name ?? null);
  protected readonly gpuName = computed(() => this.resources.snapshot()?.vram?.device_name ?? null);
  /** The accessible name of the rail's cluster: everything the full block says, in the order it says it. */
  protected readonly summary = computed(() => {
    const status = this.status();
    return this.translator.t('shell.status.summary', {
      text: this.word(status.text).toLocaleLowerCase('it'),
      image: this.word(status.image).toLocaleLowerCase('it'),
      vram: this.vram() === null ? this.vramText().toLocaleLowerCase('it') : this.vramText(),
    });
  });

  constructor() {
    if (matchesMedia(RAIL_QUERY)) {
      this.hold(true);
    }
    const stop = watchMedia(RAIL_QUERY, (matches) => this.hold(matches));
    inject(DestroyRef).onDestroy(() => {
      stop();
      this.hold(false);
    });
  }

  protected word(state: RuntimeState): string {
    return this.translator.t(RUNTIME_WORDS[state]);
  }

  protected dot(state: RuntimeState): string {
    return `ob-status-dot ${RUNTIME_DOTS[state] ?? ''}`.trim();
  }

  /** The information popover opened or closed (`popovertarget`): it is placed under its button when it opens. */
  protected toggled(event: Event): void {
    const open = (event as ToggleEvent).newState === 'open';
    this.infoOpen.set(open);
    const panel = this.infoPanel()?.nativeElement;
    const button = this.info()?.nativeElement;
    if (open && panel !== undefined && button !== undefined) {
      placePopover(panel, button, 'start');
    }
  }

  private hold(wanted: boolean): void {
    if (wanted && !this.holding) {
      this.holding = true;
      this.resources.acquire();
    } else if (!wanted && this.holding) {
      this.holding = false;
      this.resources.release();
    }
  }
}
