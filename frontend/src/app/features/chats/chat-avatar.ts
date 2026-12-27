// lyr-chat-avatar: the round picture of a chat, which in a group is made of two characters and counts the others.
import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { AVATAR_SIZES, AvatarSize, ObAvatar } from '../../shared/ui/avatar';
import { Conversation, groupMembers } from './chats.model';

/** The share of the whole that each picture of a group takes, so the two overlap and both faces stay readable. */
const PART = 0.7;

/** How many characters of a group are drawn; the others are counted. */
const FACES = 2;

/**
 * The picture of the character of the chat, or the first two of a group, one over the other in the same room, with the
 * number of the others in the corner that the two leave free. While the chat is loading it shows the initial of `name`.
 * It is decorative: the name of the chat is written next to it.
 */
@Component({
  selector: 'lyr-chat-avatar',
  imports: [ObAvatar],
  template: `
    @for (member of faces(); track member.character_id; let second = $odd) {
      <ob-avatar [class.second]="second" [ring]="second" [name]="member.first_name" [src]="member.avatar_url" [size]="part()" />
    } @empty {
      <ob-avatar [name]="name()" [src]="chat()?.avatar_url ?? null" [size]="size()" />
    }
    @if (more() > 0) {
      <span class="more" aria-hidden="true">+{{ more() }}</span>
    }
  `,
  styleUrl: './chat-avatar.scss',
  host: { '[style.--chat-avatar]': "size() + 'px'" },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ChatAvatar {
  readonly chat = input.required<Conversation | null>();
  readonly name = input.required<string>();
  readonly size = input.required<AvatarSize>();

  protected readonly faces = computed(() => groupMembers(this.chat()).slice(0, FACES));
  protected readonly more = computed(() => groupMembers(this.chat()).length - FACES);
  /** The largest size of `ob-avatar` within the share. */
  protected readonly part = computed<AvatarSize>(
    () => AVATAR_SIZES.filter((candidate) => candidate <= this.size() * PART).at(-1) ?? AVATAR_SIZES[0],
  );
}
