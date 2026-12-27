// Shapes of the conversation and character routes. The committed OpenAPI document does not hold these routes yet;
// once `backend/openapi.json` is regenerated, replace these interfaces with the generated types.

import { ImageProposal } from '../conversation/conversation.model';
import { VoiceReplies } from '../settings/app-settings.model';

/** The states a conversation can be in. A deleted conversation is gone for good: no route returns it again. */
export type ConversationStatus = 'active' | 'archived';

/** The newest finished message of a chat, for the row's preview. `text` is already cut to 140 characters. */
export interface LastMessage {
  readonly author: 'user' | 'character' | 'system';
  readonly kind: string;
  readonly text: string;
  /** Whether it has a sound to play. The text of a voice message is empty until its transcript is there. */
  readonly voice: boolean;
  /** The character that wrote it; null (or absent) for the user. */
  readonly character_id?: string | null;
}

/** One character of a chat. */
export interface ChatMember {
  readonly character_id: string;
  readonly first_name: string;
  /** First and last name. */
  readonly name: string;
  readonly avatar_url: string | null;
  /** Its number in the chat, from 0, which nobody else ever takes. Absent, it is its place among the members. */
  readonly place?: number;
  /** The number of the last message before it came; 0 (or absent) for one that was there from the start. */
  readonly joined_seq?: number;
  /** The number of the last message before it left; null (or absent) while it is there. */
  readonly left_seq?: number | null;
}

/** How many characters of a group answer a message that calls nobody: all of them, or two at a time (ADR 0120). */
export type GroupReplyMode = 'all' | 'some';

/** What the character is doing in a chat: producing text, drawing an image, or waiting in the queue. */
export type ConversationActivity = 'typing' | 'drawing' | 'queued';

/** When the character answers by voice in one chat; `default` follows the setting `voice.replies` (ADR 0095). */
export type ChatVoiceReplies = 'default' | VoiceReplies;

/** One row of `GET /conversations` (docs/api.md, Conversations). */
export interface Conversation {
  readonly id: string;
  /** The character of the chat, the first of a group. */
  readonly character_id: string;
  readonly character_name: string;
  /** Every character that is in the chat, in their order. Read them through `groupMembers`. */
  readonly members?: readonly ChatMember[];
  /** The characters that left the group, whose messages stay (ADR 0120). Read them through `memberOf`. */
  readonly past_members?: readonly ChatMember[];
  /** Who answers in the group; null (or absent) in a chat with one character. */
  readonly group_reply_mode?: GroupReplyMode | null;
  /** Whether the user chose `group_reply_mode`; otherwise it follows how many characters there are. */
  readonly group_reply_mode_chosen?: boolean;
  /** Whether a character answers another one that asks it something; null (or absent) in a chat with one character. */
  readonly group_cross_replies?: boolean | null;
  /** As `group_reply_mode_chosen`, for `group_cross_replies`. */
  readonly group_cross_replies_chosen?: boolean;
  readonly title: string;
  readonly language: string | null;
  readonly effective_language: string;
  readonly status: ConversationStatus;
  readonly pinned: boolean;
  readonly pinned_at: string | null;
  readonly shares_memory: boolean;
  /** While true the character goes along with every request of the user in this chat; the safety limits stay. */
  readonly debug_mode: boolean;
  /** Whether the character may write first in this chat: the chat's own switch, which says nothing of the global one. */
  readonly proactive_enabled?: boolean;
  readonly unread_count: number;
  readonly last_message_at: string | null;
  readonly created_at: string;
  readonly updated_at: string;
  /** The thumbnail route of the character's primary avatar; null (or absent) while it has none. */
  readonly avatar_url?: string | null;
  /** The scenario the chat started from, null once it is deleted; `scenario_title` is the title of the chat's copy. */
  readonly scenario_id?: string | null;
  readonly scenario_title?: string | null;
  /** The finished messages of the character after the read mark; the user's own messages never count. */
  readonly last_message?: LastMessage | null;
  readonly activity?: ConversationActivity | null;
  /** The character that `activity` is about; null (or absent) with no activity. */
  readonly activity_character_id?: string | null;
  /** Whether the reply that `activity` calls `typing` is a voice message; absent means no. */
  readonly recording?: boolean;
  /** Absent means `default`. */
  readonly voice_replies?: ChatVoiceReplies;
  /** The persona the chat started with, which never changes; null (or absent) only for a row older than P11. */
  readonly persona_id?: string | null;
  readonly persona_name?: string | null;
  /** What the character knows of the user from the start of this chat only; empty when nothing was written. */
  readonly persona_note?: string;
  /**
   * The code of the language the user's newest messages are written in, null while they do not tell it. Only an open chat
   * has it: the list always gives null.
   */
  readonly written_language?: string | null;
  /**
   * The photo the character offers while it waits for an answer, null (or absent) with none. Only an open chat has it: the
   * list always gives null. `ConversationStore.proposal` follows it live.
   */
  readonly image_proposal?: ImageProposal | null;
}

const NOBODY: readonly ChatMember[] = [];

/** The characters that are in a group (ADR 0090); none for a chat with one, where `character_name` says who it is. */
export function groupMembers(chat: Conversation | null): readonly ChatMember[] {
  const members = chat?.members ?? NOBODY;
  return members.length > 1 ? members : NOBODY;
}

/** Who is in a group, then who left it (ADR 0120); nobody for a chat with one character. */
export function everyoneIn(chat: Conversation | null): readonly ChatMember[] {
  const members = groupMembers(chat);
  return members.length > 0 ? [...members, ...(chat?.past_members ?? NOBODY)] : NOBODY;
}

/**
 * The character `id` of a group, also one that left it, because it wrote its messages all the same. Null for no id, for
 * one that was never in it, and in a chat with one character.
 */
export function memberOf(chat: Conversation | null, id: string | null | undefined): ChatMember | null {
  return everyoneIn(chat).find((member) => member.character_id === id) ?? null;
}

/** The name of an open chat: the title of a group, else its character; empty while there is no chat. */
export function chatName(chat: Conversation | null): string {
  return (groupMembers(chat).length > 0 ? chat?.title : chat?.character_name) ?? '';
}

/** The names of the characters of a chat where its title does not say them; empty where it does. */
export function namesBesideTitle(chat: Conversation): string {
  const members = groupMembers(chat);
  const names = members.length > 0 ? members.map((member) => member.first_name).join(', ') : chat.character_name;
  return names === chat.title ? '' : names;
}

/** How a group answers while the user has chosen nothing. */
export interface AutomaticAnswers {
  readonly mode: GroupReplyMode;
  readonly cross: boolean;
}

/** How a group of `size` characters answers by itself: the same rule as the backend's `Conversation` (ADR 0120). */
export function automaticAnswers(size: number): AutomaticAnswers {
  return size > 2 ? { mode: 'some', cross: true } : { mode: 'all', cross: false };
}

/** The names that no character of a group can have because the user has them: the persona's whole name and its first word. */
export function namesOfPersona(persona: string | null | undefined): readonly string[] {
  const whole = persona?.trim() ?? '';
  return whole === '' ? [] : [...new Set([whole, whole.split(/\s+/)[0] ?? whole])];
}

export interface ConversationList {
  readonly items: readonly Conversation[];
}

/** How many characters a group has at most (backend `MAX_MEMBERS`, ADR 0120). */
export const MAX_MEMBERS = 6;

/** What a new chat starts from. Whatever is left out takes the server's default. */
export interface NewChat {
  /** The characters, the first of the chat first; more than one make a group (ADR 0090). */
  readonly characterIds: readonly [string, ...string[]];
  /** Null follows the scenario, else the first character. */
  readonly language?: string | null;
  readonly scenarioId?: string | null;
  /** Null lets the server take the scenario's persona, else the default one. */
  readonly personaId?: string | null;
  /** What the character knows of the user at the start; blank means nothing. */
  readonly personaNote?: string;
  /** Whether it and the character's other chats that share theirs read each other's memories (ADR 0079). */
  readonly sharesMemory?: boolean;
  /** The worlds linked to this chat alone, beside those of its characters and of its scenario (ADR 0118). */
  readonly worldIds?: readonly string[];
}

/** The grammatical gender values of a character card. */
export type GrammaticalGender = 'femminile' | 'maschile' | 'non_indicato';

/** One character as `GET /characters` lists it. */
export interface Character {
  readonly id: string;
  readonly first_name: string;
  readonly last_name: string | null;
  readonly full_name: string;
  readonly age: number;
  readonly grammatical_gender: GrammaticalGender;
  readonly primary_language: string;
  readonly status: 'active' | 'archived';
  readonly created_at: string;
  readonly updated_at: string;
  /** The card's job; null (or absent, before P13.10) when the card has none. */
  readonly occupation?: string | null;
  /** The thumbnail route of the primary avatar, the same as a chat row's; null (or absent) while there is none. */
  readonly avatar_url?: string | null;
}

export interface CharacterList {
  readonly items: readonly Character[];
}

/** How a character's pictures are drawn (backend `RenderStyle`, ADR 0104). */
export type RenderStyle = 'anime' | 'realistic';

/** The body of `POST /characters` as the minimal form sends it. */
export interface NewCharacter {
  readonly first_name: string;
  readonly last_name: string | null;
  readonly age: number;
  readonly grammatical_gender: GrammaticalGender;
  readonly primary_language: string;
  readonly visual: { readonly render_style: RenderStyle };
}

/** The codes the prompt knows by name (backend `LANGUAGE_NAMES`). */
export const LANGUAGE_CODES = ['it', 'en', 'fr', 'de', 'es'] as const;
export type LanguageCode = (typeof LANGUAGE_CODES)[number];
