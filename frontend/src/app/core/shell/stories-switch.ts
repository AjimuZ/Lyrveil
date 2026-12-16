// lyr-stories-switch: the phones' segmented switch between the two screens behind the Storie navigation item.
import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../i18n/translate-pipe';
import { TextKey } from '../i18n/translator';
import { IconName } from '../../shared/ui/icon-names';
import { ObIcon } from '../../shared/ui/icon';

/** The screens that Storie groups on phones; both are real routes (ADR 0057, Navigation). */
export type StoriesScreen = 'scenarios' | 'worlds';

interface StoriesLink {
  readonly id: StoriesScreen;
  readonly path: string;
  readonly label: TextKey;
  readonly icon: IconName;
}

export const STORIES_LINKS: readonly StoriesLink[] = [
  { id: 'scenarios', path: '/scenarios', label: 'nav.scenarios', icon: 'book-open' },
  { id: 'worlds', path: '/worlds', label: 'nav.worlds', icon: 'globe' },
];

/**
 * A `nav` named **Storie** with two links, **Scenari** and **Mondi**; the one for `current` carries
 * `aria-current="page"`. It shows only under 640 px, where the bottom navigation has a single Storie item; wider
 * layouts list Scenari and Mondi in the navigation itself, so the host is hidden there.
 */
@Component({
  selector: 'lyr-stories-switch',
  imports: [RouterLink, TranslatePipe, ObIcon],
  template: `
    <nav class="switch" [attr.aria-label]="'nav.stories' | t">
      @for (link of links; track link.id) {
        <a class="item" [routerLink]="link.path" [attr.aria-current]="link.id === current() ? 'page' : null">
          <ob-icon [name]="link.icon" [size]="18" />{{ link.label | t }}
        </a>
      }
    </nav>
  `,
  styleUrl: './stories-switch.scss',
  host: { class: 'ob-only-phone' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class StoriesSwitch {
  /** The screen that hosts the switch. */
  readonly current = input.required<StoriesScreen>();

  protected readonly links = STORIES_LINKS;
}
