// lyr-main-nav: the one navigation landmark of the shell, drawn as a bottom bar, an icon rail or a labelled sidebar.
import { ChangeDetectionStrategy, Component, OnInit, computed, inject, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../i18n/translate-pipe';
import { TextKey, Translator } from '../i18n/translator';
import { IconName } from '../../shared/ui/icon-names';
import { ObIcon } from '../../shared/ui/icon';
import { UnreadTotal } from '../../features/chats/unread-total';
import { pathOf } from './focus';
import { RailTip } from './rail-tip';
import { isStoriesUrl } from './viewport';

/** The destinations of the navigation. `stories` is the phones' single item for the scenarios and the worlds. */
export type NavItemId = 'chats' | 'characters' | 'stories' | 'scenarios' | 'worlds' | 'gallery' | 'settings';

export interface NavItem {
  readonly id: NavItemId;
  readonly path: string;
  readonly label: TextKey;
  readonly icon: IconName;
  /** `phone`: under 640 px only; `wide`: from 640 px only; absent: at every width. */
  readonly only?: 'phone' | 'wide';
}

/**
 * The items in order (ADR 0057, Navigation). Phones show five: Chat, Personaggi, Storie, Immagini, Impostazioni. Wider
 * layouts show six, with Scenari and Mondi in place of Storie. Modelli AI, Risorse AI and Le tue persone are reached
 * from Impostazioni.
 */
export const NAV_ITEMS: readonly NavItem[] = [
  { id: 'chats', path: '/chats', label: 'nav.chats', icon: 'message-square-more' },
  { id: 'characters', path: '/characters', label: 'nav.characters', icon: 'users' },
  { id: 'stories', path: '/scenarios', label: 'nav.stories', icon: 'book-open', only: 'phone' },
  { id: 'scenarios', path: '/scenarios', label: 'nav.scenarios', icon: 'book-open', only: 'wide' },
  { id: 'worlds', path: '/worlds', label: 'nav.worlds', icon: 'globe', only: 'wide' },
  { id: 'gallery', path: '/gallery', label: 'nav.gallery', icon: 'image' },
  { id: 'settings', path: '/settings', label: 'nav.settings', icon: 'settings' },
];

/** The most digits the badge shows; above it reads "99+" while the description keeps the exact number. */
export const BADGE_MAX = 99;

/**
 * Whether item `id` is the current one for the router URL `url`. An item is current on its own path and below it, so
 * Chat stays current in a conversation and Impostazioni on Modelli AI, Risorse AI and Le tue persone. Storie is current
 * on the scenarios and on the worlds.
 */
export function isNavItemCurrent(id: NavItemId, url: string): boolean {
  if (id === 'stories') {
    return isStoriesUrl(url);
  }
  const item = NAV_ITEMS.find((candidate) => candidate.id === id);
  if (item === undefined) {
    return false;
  }
  const path = pathOf(url).replace(/\/+$/, '');
  return path === item.path || path.startsWith(`${item.path}/`);
}

/**
 * The shell's `<nav>` "Navigazione principale". Its links sit directly in the `nav`, not in list items, so a screen's
 * first `li` is always its own (the e2e specs count on it). The current link has `aria-current="page"` and the active
 * pill. **Chat** shows the unread total of `UnreadTotal` as a badge whose digits are hidden from assistive technology;
 * the count in words is the link's description ("3 messaggi non letti"), so the link's name stays "Chat". Under 640 px
 * the stylesheet lays it out as the bottom bar, from 640 px as the 72 px icon rail, whose labels become tooltips
 * (`RailTip`) and stay the accessible names, and from 1280 px as the labelled sidebar.
 */
@Component({
  selector: 'lyr-main-nav',
  imports: [RouterLink, TranslatePipe, ObIcon, RailTip],
  templateUrl: './main-nav.html',
  styleUrl: './main-nav.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class MainNav implements OnInit {
  private readonly translator = inject(Translator);
  private readonly unreadTotal = inject(UnreadTotal);

  /** The router URL after redirects, from the shell. */
  readonly url = input.required<string>();

  protected readonly items = NAV_ITEMS;
  protected readonly unread = this.unreadTotal.total;
  protected readonly badge = computed(() => {
    const count = this.unread();
    return count > BADGE_MAX ? `${BADGE_MAX}+` : String(count);
  });
  protected readonly unreadText = computed(() => {
    const count = this.unread();
    return count > 0 ? this.translator.plural('chats.unread', count) : '';
  });

  ngOnInit(): void {
    this.unreadTotal.start();
  }

  protected current(id: NavItemId): boolean {
    return isNavItemCurrent(id, this.url());
  }
}
