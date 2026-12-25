// What a character is doing in a chat, in words: for its row in the list and for the header of the open chat.
import { TextKey, Translator } from '../../core/i18n/translator';
import { ChatMember, ConversationActivity } from './chats.model';

/** An activity of the server, or the voice message that `typing` can be. */
export type Doing = ConversationActivity | 'recording';

const ALONE: Readonly<Record<Doing, TextKey>> = {
  typing: 'chats.activity.typing',
  recording: 'chats.activity.recording',
  drawing: 'chats.activity.drawing',
  queued: 'chats.activity.queued',
};

/** `member` is the character of a group that does it, or null where nobody else could. A queue has no name in it. */
export function activityText(translator: Translator, doing: Doing, member: ChatMember | null): string {
  return member === null || doing === 'queued'
    ? translator.t(ALONE[doing])
    : translator.t(`chats.activity.${doing}By`, { name: member.first_name });
}
