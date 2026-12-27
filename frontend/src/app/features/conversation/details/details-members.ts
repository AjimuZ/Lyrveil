// lyr-details-members: who is in the open group, with the characters to add and those to remove.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
  effect,
  inject,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import { RouterLink } from '@angular/router';

import { toApiError } from '../../../core/api/api-error';
import { TranslatePipe } from '../../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../../core/i18n/translator';
import { ObAvatar } from '../../../shared/ui/avatar';
import { ObDialog } from '../../../shared/ui/dialog';
import { ObIcon } from '../../../shared/ui/icon';
import { CharacterPicker } from '../../chats/character-picker';
import { ChatsStore } from '../../chats/chats-store';
import { Character, ChatMember, MAX_MEMBERS, everyoneIn, namesOfPersona } from '../../chats/chats.model';
import { ConversationStore } from '../conversation-store';

/**
 * **Personaggi del gruppo** (ADR 0120): who is in the open group, in their order, each with the way to its profile. The
 * one that the chat started with says that it stays; every other one has **Rimuovi**, while more than two are there.
 *
 * **Rimuovi** asks once, and says what stays and until when it can be undone. A removal that can still be taken back has
 * its own row with **Annulla**, which goes once somebody has written. Who leaves before anybody has written since it came
 * leaves no trace: there is no row, and the picker offers it as anybody else. **Aggiungi personaggi** opens the picker of
 * **Nuova conversazione**, without who is or was in the group and with the names of all of them, and the user's, taken.
 * Before it adds anybody it says that they read the whole chat, and that in a chat that shares its memories they bring
 * those of their other chats. Several are added one after the other, up to the first that the server refuses.
 *
 * While a message of the chat is still to come, and in an archived chat, nothing can change and a line says why. The
 * server has the last word: its reason is shown in the open dialog, else over the list. One change runs at a time; a
 * dialog that is closed meanwhile lets the one on its way end and asks for no more.
 */
@Component({
  selector: 'lyr-details-members',
  imports: [RouterLink, TranslatePipe, CharacterPicker, ObAvatar, ObDialog, ObIcon],
  templateUrl: './details-members.html',
  styleUrl: './details-members.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DetailsMembers {
  private readonly store = inject(ConversationStore);
  private readonly chats = inject(ChatsStore);
  private readonly translator = inject(Translator);
  private readonly injector = inject(Injector);
  private readonly title = viewChild.required<ElementRef<HTMLElement>>('title');
  private latestLoad = 0;

  protected readonly chat = this.store.conversation;
  protected readonly members = this.store.group;
  /** The dialog that chooses who to add is open. */
  protected readonly adding = signal(false);
  /** The character that the open question is about, or null while there is none. */
  protected readonly leaving = signal<ChatMember | null>(null);
  protected readonly busy = signal(false);
  /** Why the last change was refused, or null. */
  protected readonly refusal = signal<string | null>(null);
  /** What the last change did, for a screen reader: the list shows it to everybody else. */
  protected readonly done = signal('');

  protected readonly loading = signal(false);
  /** Every active character, as the picker last read them. */
  private readonly characters = signal<readonly Character[]>([]);
  protected readonly chosen = signal<readonly string[]>([]);

  protected readonly room = computed(() => MAX_MEMBERS - this.members().length);
  /** The characters that can be added: a group never takes back one that left it, except as `returnable`. */
  protected readonly offered = computed(() => {
    const known = new Set(everyoneIn(this.chat()).map((member) => member.character_id));
    return this.characters().filter(({ id }) => !known.has(id));
  });
  /** The names that nobody new can have. Who left keeps its own, because its messages still have it. */
  protected readonly taken = computed(() => [
    ...everyoneIn(this.chat()).map((member) => member.first_name),
    ...namesOfPersona(this.chat()?.persona_name),
  ]);
  /** The number of the last message, 0 while nobody has written. */
  private readonly newest = computed(() => this.store.messages().at(-1)?.seq ?? 0);
  /** Those whose removal can be taken back: nobody has written since. */
  protected readonly returnable = computed(() =>
    (this.chat()?.past_members ?? []).filter((member) => (member.left_seq ?? -1) >= this.newest()),
  );
  /** Somebody left the group for good, so the picker is without them and says why. */
  protected readonly gone = computed(() => (this.chat()?.past_members ?? []).length > this.returnable().length);
  /** Why nobody can be added or removed now, or null. */
  protected readonly obstacle = computed<TextKey | null>(() => {
    if (this.chat()?.status === 'archived') {
      return 'conv.details.members.archived';
    }
    return this.store.producing() ? 'conv.details.members.wait' : null;
  });
  protected readonly leavingTitle = computed(() =>
    this.translator.t('conv.details.members.removeTitle', { name: this.leaving()?.first_name ?? '' }),
  );
  /** What the question says: nobody has written since the character came, or it leaves something behind. */
  protected readonly leavingText = computed<TextKey>(() =>
    (this.leaving()?.joined_seq ?? 0) >= this.newest() ? 'conv.details.members.removeUnread' : 'conv.details.members.removeText',
  );
  private readonly chatId = computed(() => this.chat()?.id ?? null);

  constructor() {
    // The docked panel stays while the chat beside it changes: a question and a reason belong to the chat they were for.
    effect(() => {
      this.chatId();
      untracked(() => {
        this.latestLoad += 1;
        this.adding.set(false);
        this.leaving.set(null);
        this.refusal.set(null);
        this.done.set('');
      });
    });
  }

  /** **Aggiungi personaggi**: opens the picker with nobody chosen and reads the characters. */
  protected async openPicker(): Promise<void> {
    if (this.busy() || this.obstacle() !== null) {
      return;
    }
    const ticket = ++this.latestLoad;
    this.refusal.set(null);
    this.chosen.set([]);
    this.characters.set([]);
    this.loading.set(true);
    this.adding.set(true);
    try {
      const found = await this.chats.listCharacters();
      if (ticket === this.latestLoad) {
        this.characters.set(found);
      }
    } catch (failure) {
      if (ticket === this.latestLoad) {
        this.refusal.set(this.reasonOf(failure));
      }
    } finally {
      if (ticket === this.latestLoad) {
        this.loading.set(false);
      }
    }
  }

  /** The picker closed: by Esc, a click on the backdrop or **Annulla**. */
  protected pickerChanged(open: boolean): void {
    if (!open) {
      this.adding.set(false);
      this.latestLoad += 1;
      this.refusal.set(null);
    }
  }

  /** **Aggiungi**: adds the chosen characters in the order of the choice, and closes the picker after the last one. */
  protected async add(): Promise<void> {
    const wanted = this.chosen();
    if (wanted.length === 0) {
      return;
    }
    const names: string[] = [];
    await this.change(async (same) => {
      try {
        for (const id of wanted) {
          const name = this.characters().find((character) => character.id === id)?.first_name ?? '';
          await this.store.addMember(id);
          names.push(name);
          this.chosen.update((ids) => ids.filter((other) => other !== id));
          if (!same() || !this.adding()) {
            return;
          }
        }
        this.adding.set(false);
      } finally {
        if (same() && names.length > 0) {
          this.say('conv.group.added', names.join(', '));
        }
      }
    });
  }

  /** **Rimuovi**: asks once before the character leaves. */
  protected ask(member: ChatMember): void {
    if (this.busy() || this.obstacle() !== null) {
      return;
    }
    this.refusal.set(null);
    this.leaving.set(member);
  }

  /** The question closed: by Esc, a click on the backdrop or **Annulla**. */
  protected questionChanged(open: boolean): void {
    if (!open) {
      this.leaving.set(null);
      this.refusal.set(null);
    }
  }

  protected async remove(): Promise<void> {
    const member = this.leaving();
    if (member === null) {
      return;
    }
    await this.change(async (same) => {
      await this.store.removeMember(member.character_id);
      if (same()) {
        this.leaving.set(null);
        this.say('conv.group.removed', member.first_name);
      }
    });
  }

  /** **Annulla** beside a removal: the character is in the group again, as if it had never left. */
  protected async undo(member: ChatMember): Promise<void> {
    if (this.obstacle() !== null) {
      return;
    }
    await this.change(async (same) => {
      await this.store.addMember(member.character_id);
      if (same()) {
        this.say('conv.details.members.undone', member.first_name);
      }
    });
  }

  /** Runs one change at a time and keeps its refusal. `same` tells whether the chat it is for is still the open one. */
  private async change(work: (same: () => boolean) => Promise<void>): Promise<void> {
    if (this.busy()) {
      return;
    }
    const chat = this.chatId();
    const same = (): boolean => chat === this.chatId();
    this.busy.set(true);
    this.refusal.set(null);
    this.done.set('');
    try {
      await work(same);
    } catch (failure) {
      if (same()) {
        this.refusal.set(this.reasonOf(failure));
      }
    } finally {
      this.busy.set(false);
      this.keepFocus();
    }
  }

  private reasonOf(failure: unknown): string {
    const { detail, textKey } = toApiError(failure);
    return detail ?? this.translator.t(textKey);
  }

  /** Says what was done once the dialog has closed: until then the region is outside of what a screen reader reads. */
  private say(text: 'conv.group.added' | 'conv.group.removed' | 'conv.details.members.undone', name: string): void {
    afterNextRender(() => this.done.set(this.translator.t(text, { name })), { injector: this.injector });
  }

  /** Moves the focus to the title when the control that had it went away, so the keyboard keeps its place. */
  private keepFocus(): void {
    afterNextRender(
      () => {
        if (document.activeElement === null || document.activeElement === document.body) {
          this.title().nativeElement.focus({ preventScroll: true });
        }
      },
      { injector: this.injector },
    );
  }
}
