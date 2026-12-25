// ob-avatar: a round picture of a character or person, or their initial when there is no picture.
import { ChangeDetectionStrategy, Component, booleanAttribute, computed, input, linkedSignal } from '@angular/core';

/** The sizes of the prototype, in CSS pixels, from 32 for small lists to 96 for a profile hero, and 28 inside a group. */
export const AVATAR_SIZES = [28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 72, 80, 88, 96] as const;
export type AvatarSize = (typeof AVATAR_SIZES)[number];

/** The first character of the trimmed `name`, uppercased in Italian; empty for a blank name. */
export function initialOf(name: string): string {
  return [...name.trim()][0]?.toLocaleUpperCase('it') ?? '';
}

/**
 * Shows `src` when there is one and it loads; otherwise the initial of `name` in white on the profile gradient
 * (4.53:1 at its lightest end). It never draws a made-up picture. Without `alt` the avatar is decorative, because the
 * name is written next to it; with `alt` it is an image with that name. `ring` adds 3 px of `--ob-bg` around the circle,
 * to separate it from a picture it overlaps.
 */
@Component({
  selector: 'ob-avatar',
  template: `
    @if (showImage()) {
      <img class="image" [src]="src()" alt="" decoding="async" (error)="broken.set(true)" />
    } @else {
      <span class="initial" aria-hidden="true">{{ initial() }}</span>
    }
  `,
  styleUrl: './avatar.scss',
  host: {
    '[attr.data-size]': 'size()',
    '[style.--size]': "size() + 'px'",
    '[class.ring]': 'ring()',
    '[attr.role]': "alt() ? 'img' : null",
    '[attr.aria-label]': 'alt() || null',
    '[attr.aria-hidden]': "alt() ? null : 'true'",
  },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ObAvatar {
  readonly name = input.required<string>();
  readonly src = input<string | null>(null);
  readonly size = input<AvatarSize>(48);
  readonly alt = input('');
  readonly ring = input(false, { transform: booleanAttribute });

  /** True after the current `src` failed to load; a new `src` gets a new try. */
  protected readonly broken = linkedSignal<string | null, boolean>({ source: this.src, computation: () => false });
  protected readonly showImage = computed(() => !!this.src() && !this.broken());
  protected readonly initial = computed(() => initialOf(this.name()));
}
