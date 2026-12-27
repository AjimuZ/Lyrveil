// Screen 2 of docs/frontend.md: the conversation with its messages, live reply, composer and message actions.
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  Injector,
  afterEveryRender,
  afterNextRender,
  computed,
  effect,
  inject,
  input,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import { NavigationEnd, Router, RouterLink } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { filter } from 'rxjs';

import { VoicePlayer } from '../../core/audio/voice-player';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { ObAvatar } from '../../shared/ui/avatar';
import { ObDialog } from '../../shared/ui/dialog';
import { ObEmptyState } from '../../shared/ui/empty-state';
import { ObIcon } from '../../shared/ui/icon';
import { LongPressEvent, ObLongPress, afterRelease } from '../../shared/ui/long-press';
import { hasOpenPopover } from '../../shared/ui/popover';
import { ObSkeleton } from '../../shared/ui/skeleton';
import { TextKey, Translator } from '../../core/i18n/translator';
import { Announcer } from '../../core/shell/announcer';
import { LIST_QUERY, NARROW_QUERY, TOUCH_QUERY, isDetailsUrl, matchesMedia, watchMedia } from '../../core/shell/viewport';
import { DownloadDialog } from '../models/download-dialog';
import { ModelDownloadsStore } from '../models/model-downloads-store';
import { ShortcutService } from '../shortcuts/shortcut-service';
import { ChatCues } from './chat-cues';
import { ChatFind } from './chat-find';
import { ChatFindStore } from './chat-find-store';
import { ChatPhotos } from './chat-photos';
import { ConversationComposer } from './conversation-composer';
import { ConversationHeader, SelectionAction, SelectionTools } from './conversation-header';
import { ConversationStore, isActive, isDrawing, isPhoto } from './conversation-store';
import { MAX_MESSAGE_CHARS, Message, imageThumbnailUrl } from './conversation.model';
import { dayKey, formatClock, formatDayLabel, relativeDay } from './day-label';
import { ConversationDetails } from './details/conversation-details';
import { ConversationDetailsStore } from './details/conversation-details-store';
import { DirectionDialog } from './direction-dialog';
import { loadDraft, saveDraft } from './draft-storage';
import { memberChanges } from './group-history';
import { ImageProgress, PHASE_TEXT, progressFraction } from './image-request';
import { LanguageNotice } from './language-notice';
import { startsGroup } from './message-group';
import { ProposalCard } from './proposal-card';
import { RememberMessage } from './remember-message';
import { ReplyMemories } from './reply-memories';
import { PickedDirection, RegenerateMenu } from './regenerate-menu';
import { SpeakMenu } from './speak-menu';
import { VirtualSpacer } from './virtual-spacer';
import { offsetOf, virtualWindow } from './virtual-window';
import { VoiceAbilitiesStore } from './voice-abilities';
import { VoiceHelp } from './voice-help';
import { VoiceInput } from './voice-input';
import {
  VoiceView,
  canTranscribeAgain,
  isRecording,
  lacksTranscript,
  noTranscriptReason,
  takeView,
  voiceView,
} from './voice-message';
import { VoiceNote } from './voice-note';
import { VoiceRecorderBar } from './voice-recorder-bar';
import { VoiceRequest } from './voice-request';

/**
 * Where a long press on a message opens the selection bar: phones, and touch screens of any width, which have no hover
 * to show the message's tools. Elsewhere a right click keeps the browser's own menu.
 */
export const SELECT_QUERY = `${NARROW_QUERY}, (hover: none)`;

/** How far from the bottom, in pixels, the list still counts as "at the bottom" and follows new text. */
const BOTTOM_SLACK_PX = 80;
/** How close to the top the list loads the next older page. */
const TOP_SLACK_PX = 40;

/**
 * From this many rows (messages, day separators and who came or left) the list is virtual: only the rows near the viewport are in the
 * DOM, and two spacers stand in for the others. A shorter list is drawn whole, which keeps every row reachable by
 * assistive technology and by the browser's own find.
 */
export const VIRTUAL_FROM = 200;
/** Pixels drawn above and below the viewport, so ordinary scrolling and a keyboard step never meet an empty edge. */
const OVERSCAN_PX = 800;
/** The height assumed for a row that was never drawn; a row replaces it with its real height once it has been. */
const ESTIMATE_MESSAGE_PX = 96;
const ESTIMATE_LINE_PX = 48;

/** How many message numbers before a match are loaded with it, so that it is read in its context. */
const FIND_CONTEXT = 20;
/**
 * The most renders a match is centred over while the rows around it turn out shorter or taller than assumed (`centre`).
 * Rows of one line, the shortest, settle in 8 on a phone or a laptop, and Angular stops a change detection after 10.
 */
const CENTRE_TURNS = 8;

/**
 * How long a button ignores a tap when it has just taken the place of the button used, so that a double tap does one
 * thing: the microphone once the composer is empty again, and **Ferma** once the offer of a photo is accepted.
 */
const SECOND_TAP_MS = 500;

/** How long the banner of **Ricorda questo** stays: one of its sentences names a place to go to. */
const REMEMBERED_MS = 6000;

/** The statuses of a character message that count as "the character has started answering". */
const STARTED: ReadonlySet<string> = new Set(['streaming', 'complete', 'interrupted']);

/**
 * How many colours the names of a group have (`.author`), one for each character that it can hold. The place of a
 * character gives its colour, so nobody changes colour when another one leaves. A colour comes back only for the
 * seventh character of the same chat, and the name is always written.
 */
const NAME_COLORS = 6;

/** What the template draws for one message: its text, state and which actions apply. */
export interface MessageRow {
  readonly kind: 'message';
  readonly key: string;
  readonly message: Message;
  /** The text to show: the streamed text while the reply is produced, the stored text otherwise. */
  readonly text: string;
  readonly clock: string;
  readonly mine: boolean;
  /** Who wrote it, in words. */
  readonly name: string;
  /** In a group, the character that wrote it: its picture, and the colour of its name, null for one not known yet. */
  readonly member: { readonly avatarUrl: string | null; readonly color: number | null } | null;
  /** The reply is produced but nothing has arrived: show the typing indicator or the queue note. */
  readonly waiting: boolean;
  /** The reply is queued behind image work: the queue note says it answers once the image is done. */
  readonly afterImage: boolean;
  readonly canEdit: boolean;
  readonly canDelete: boolean;
  /** The last message, a finished text of a character: its other versions can be shown, also when that one has left. */
  readonly canCompare: boolean;
  readonly canRegenerate: boolean;
  /** A finished text of the character: **Perché questa risposta** can say which memories it had. */
  readonly canExplain: boolean;
  /** A finished text, of the user or of the character: **Ricorda questo** can make a memory of it. */
  readonly canRemember: boolean;
  /** A finished text of the character without a sound to play: **Ascolta** asks for one. */
  readonly canListen: boolean;
  readonly isLast: boolean;
  /** The first message of a run by one author under one day separator: its bubble has the tail (`message-group.ts`). */
  readonly groupStart: boolean;
  /** The user's message shows two checks: the server says `read`, or the character has started answering after it. */
  readonly read: boolean;
  /** The message's image, drawn as its thumbnail, or null when it has none (yet). */
  readonly image: { readonly id: string; readonly thumbnailUrl: string } | null;
  /** The message is an image still being drawn: show its progress instead of the typing indicator. */
  readonly drawing: boolean;
  /** The latest progress of the image being drawn, null until the first event. */
  readonly progress: ImageProgress | null;
  /** The share of the current pass that is done, 0 to 100, or null when the phase has no count. */
  readonly percent: number | null;
  /** Its job is known and can still be stopped; a drawing being saved cannot, because it ends in a moment. */
  readonly canStop: boolean;
  /** The user asked to stop it and the server has not ended it yet. */
  readonly stopping: boolean;
  /** What the bubble plays, or null for a message without a sound. */
  readonly sound: VoiceView | null;
  /** The user recorded it and its text is on its way. */
  readonly transcribing: boolean;
  /** Why a recording has no text, or null. The user then types it or, with `canRepeat`, asks for it again. */
  readonly noText: TextKey | null;
  readonly canRepeat: boolean;
  /** It has no text because the model that writes it is not on this computer: offer the download. */
  readonly offersModel: boolean;
}

/** A line between the messages: the day of those under it, or a character that came to the group or left it there. */
export interface LineRow {
  readonly kind: 'day' | 'member';
  readonly key: string;
  readonly label: string;
}

/**
 * The conversation screen. It opens the chat named by the route, follows it live through the store, and draws the
 * messages grouped under day separators. Message text is always bound as text, never as markup (T-SEC-03).
 *
 * The look is the prototype's (ADR 0057, P13.8): the header (`lyr-conversation-header`), the dimmed wallpaper in a
 * layer that stays put behind the scrolling messages, bubbles with the time inline and a tail on the first bubble of a
 * run, and the composer (`lyr-conversation-composer`). Bubble actions are copy, edit, regenerate (latest text reply),
 * alone or with a direction (`lyr-regenerate-menu`, ADR 0101), alternatives (latest text reply), **Perché questa
 * risposta** (`lyr-reply-memories`), **Ricorda questo** (`lyr-remember-message`) and delete: icon buttons beside the
 * bubble on hover and keyboard focus, and on
 * phones and touch screens the header's selection bar, opened by a long press on one message (one at a time: no batch
 * action exists). An image message shows its thumbnail with the time on it, and while it is drawn the phase and the
 * step count of the current pass. A reply or a drawing still being produced has **Ferma** under its bubble (ADR 0091).
 * In a group the first bubble of a run has the name and the picture of the character that wrote it (ADR 0090).
 * The text typed and not sent is kept per chat (`draft-storage.ts`), the user's messages show one check or two (the
 * character started answering), and the newest finished reply is reported read to the server. A thumbnail opens the
 * photo full screen (`lyr-chat-photos`), where an image can also be regenerated.
 *
 * Voice messages (ADR 0094): a message with a sound shows its player (`lyr-voice-note`) above its text, which is always
 * there. A recording of the user waits for its transcript, with **Ferma**; one that got none says why, and can be
 * transcribed again or typed, which sends it again at the end of the chat. It can be deleted in every state. The sound
 * stops when its message leaves the chat, and with the screen. While the composer is empty and voice messages can work
 * (`VoiceAbilitiesStore`), its button records: `lyr-voice-recorder-bar` then stands in for the composer until the
 * recording is sent or thrown away. The recording ends and waits in its chat when the user goes to another chat, to the
 * details page or to another screen (`VoiceInput`). Where the microphone does not open, `lyr-voice-help` says why.
 * **Ascolta** on a written message of the character asks for its sound, which starts once it is there (`VoiceRequest`).
 *
 * In a group the composer has **Fai parlare** (`lyr-speak-menu`, ADR 0120): the chosen character writes without a message
 * of the user. The reply comes as any other.
 *
 * A photo that the character offers (ADR 0117) waits under the last message, in `lyr-proposal-card`, until **Sì** or
 * **No**. It scrolls with the messages and is not one of them.
 *
 * Long histories (P08.4): history loads in pages of 50 as the user scrolls up, and from `VIRTUAL_FROM` rows on only the
 * rows near the viewport are in the DOM (`virtual-window.ts`), between two spacers sized from the measured height of
 * the rows drawn so far and an estimate for the others. A shorter list is drawn whole.
 *
 * Search (ADR 0087): Ctrl+F and the header's **Cerca nella chat** open a find bar over every message of the chat, driven
 * by `ChatFindStore`. The server finds the matches; the screen loads the history back to the current one when it is
 * not loaded yet, and scrolls to it.
 *
 * The details (P13.9, ADR 0057; the context panel of P08.2 before) are `lyr-conversation-details`, driven by the
 * screen's `ConversationDetailsStore`: from 1440 px a column beside the messages (`aside#context-panel`), collapsed or
 * restored by the header's **Dettagli** and remembered per browser; from 640 to 1439 px a drawer (a modal `<dialog>`:
 * focus stays inside, Esc and the backdrop close it, focus returns to **Dettagli**); below 640 px a page at
 * `/chats/:id/details`. That URL is a componentless child of this screen's route, so the screen stays mounted under the
 * page, hidden, with its live store, draft and scroll position.
 *
 * Keyboard and assistive technology (P08.3): the messages are a `role="log"` that is not live itself, so a streaming
 * reply is never read piece by piece; the finished reply is announced once through `Announcer`, and so is the offer of a
 * photo that comes while the chat is open. ArrowUp in an empty composer edits the user's latest message, and Esc leaves
 * the selection, the find bar, the editor or a delete confirmation.
 */
@Component({
  selector: 'lyr-conversation-screen',
  imports: [
    RouterLink,
    TranslatePipe,
    ChatFind,
    ChatPhotos,
    ConversationComposer,
    ConversationDetails,
    ConversationHeader,
    DirectionDialog,
    DownloadDialog,
    LanguageNotice,
    ObAvatar,
    ObDialog,
    ObEmptyState,
    ObIcon,
    ObLongPress,
    ObSkeleton,
    ProposalCard,
    RememberMessage,
    ReplyMemories,
    RegenerateMenu,
    SpeakMenu,
    VirtualSpacer,
    VoiceHelp,
    VoiceNote,
    VoiceRecorderBar,
  ],
  providers: [ConversationStore, ConversationDetailsStore, ChatFindStore, VoiceInput, VoiceRequest, ChatCues],
  host: { '(document:visibilitychange)': 'becameVisible()', '(keydown.escape)': 'escape($event)' },
  templateUrl: './conversation-screen.html',
  styleUrl: './conversation-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ConversationScreen {
  /** The `:conversationId` of the route, bound by the router. */
  readonly conversationId = input.required<string>();

  protected readonly store = inject(ConversationStore);
  protected readonly details = inject(ConversationDetailsStore);
  protected readonly find = inject(ChatFindStore);
  protected readonly voice = inject(VoiceInput);
  protected readonly abilities = inject(VoiceAbilitiesStore);
  protected readonly speech = inject(VoiceRequest);
  private readonly translator = inject(Translator);
  private readonly injector = inject(Injector);
  private readonly detailsShown = viewChild(ConversationDetails);
  private readonly scroller = viewChild<ElementRef<HTMLElement>>('scroller');
  private readonly list = viewChild<ElementRef<HTMLElement>>('list');
  private readonly composer = viewChild(ConversationComposer);
  private readonly recorderBar = viewChild(VoiceRecorderBar);
  private readonly router = inject(Router);
  private readonly editor = viewChild<ElementRef<HTMLTextAreaElement>>('editor');
  private readonly finder = viewChild(ChatFind);
  private readonly header = viewChild(ConversationHeader);
  private readonly why = viewChild.required(ReplyMemories);
  private readonly directionDialog = viewChild(DirectionDialog);
  private readonly rememberDialog = viewChild.required(RememberMessage);
  private readonly modelDialog = viewChild.required(DownloadDialog);
  private readonly shortcuts = inject(ShortcutService);
  private readonly announcer = inject(Announcer);
  private readonly downloads = inject(ModelDownloadsStore);
  private readonly player = inject(VoicePlayer);
  /** Whether new text scrolls into view: true until the user scrolls up. A virtual list draws the bottom while it is. */
  private readonly follow = signal(true);
  /** Pixels the viewport's top is below the top of the message list (virtual list only), and the viewport's height. */
  private readonly listScroll = signal(0);
  private readonly viewport = signal(800);
  /** The measured height of each drawn row, with the gap that follows it, by row key. Cleared when another chat opens. */
  private readonly heights = new Map<string, number>();
  /** Counts changes of `heights`, so the window is computed again when a row turns out taller or shorter than assumed. */
  private readonly heightsVersion = signal(0);
  /** The gap the list puts between rows, in pixels; a spacer stands in for rows and their gaps, minus one. */
  private rowGap = 8;
  /** The day, clock and locale each message was labelled with, so a long list is not formatted again on every change. */
  private readonly labels = new WeakMap<Message, { locale: string; day: string; clock: string }>();
  /** The newest finished reply already announced; undefined until the chat has loaded (history is no news). */
  private announcedReply: Message | null | undefined = undefined;
  /** The new version of that reply while it is being written, or null: it is news too once it is done. */
  private rewriting: string | null = null;
  /** The messages the user asked to stop, as they were then, until each one has ended. */
  private readonly ending = new Map<string, Message>();
  /** The recordings seen without their transcript, which is news once it is there. */
  private readonly untranscribed = new Set<string>();

  protected readonly draft = signal('');
  /** The message being edited and the text in its editor, or null. */
  protected readonly editing = signal<{ readonly id: string; readonly text: string } | null>(null);
  protected readonly confirmingDelete = signal<string | null>(null);
  protected readonly copied = signal(false);
  /** What **Ricorda questo** has just done, in words, or empty. It leaves after `REMEMBERED_MS`. */
  protected readonly rememberedText = signal('');
  private rememberedTimer: ReturnType<typeof setTimeout> | undefined;
  /** When the button of the composer last became the microphone under the finger. */
  private emptiedAt = 0;
  /** When the user last accepted the photo that the character offered. */
  private acceptedAt = 0;

  /** The key of the message selected by a long press (phones and touch screens), or null. */
  protected readonly selected = signal<string | null>(null);
  /** Whether a long press on a message selects it (`SELECT_QUERY`). */
  protected readonly pressSelects = signal(matchesMedia(SELECT_QUERY));

  /**
   * The chat list stands beside the conversation (900 px and up, `lyr-chats-layout`): the header leaves out **Torna
   * alle conversazioni**, which only the note of a chat that cannot be opened still offers.
   */
  protected readonly listBeside = signal(matchesMedia(LIST_QUERY));
  /** **Cerca** on the details page: the find bar opens once the URL is back on the chat. */
  private findAfterPage = false;

  /** Whether the replies wait for a text model that is not on this computer. The shell keeps the store up to date. */
  protected readonly noTextModel = computed(() => this.downloads.missing().some((model) => model.kind === 'text'));
  /** The model that transcribes, while it can be downloaded: the catalog has it and this computer has not. */
  private readonly transcriptionMissing = computed(
    () => (this.downloads.profiles() ?? []).find((model) => model.task === 'transcription' && model.state !== 'verified') ?? null,
  );

  /** Who came to the group and who left it, in the order of the messages. */
  private readonly memberChanges = computed(() => memberChanges(this.store.conversation()));

  /**
   * The messages in display order, with the day separators and the lines of who came and who left. One of those stands
   * after the message it follows and before the separator of the next day. While older messages are not loaded, one that
   * may belong among them is left out until they are.
   */
  protected readonly rows = computed<readonly (LineRow | MessageRow)[]>(() => {
    const messages = this.store.messages();
    const streams = this.store.streams();
    const latestReply = this.store.latestReply();
    const imageProgress = this.store.imageProgress();
    const waitingForImage = this.store.waitingForImage();
    const stopping = this.store.stopping();
    const group = this.store.group().length > 0;
    const transcriptionMissing = this.transcriptionMissing();
    const locale = this.translator.locale();
    const now = new Date();
    const rows: (LineRow | MessageRow)[] = [];
    const changes = this.memberChanges();
    let told = 0;
    /** Adds the lines that stand before the message numbered `seq`, and tells whether there was any. */
    const addChanges = (seq: number): boolean => {
      const before = rows.length;
      for (let change = changes[told]; change !== undefined && change.seq < seq; change = changes[++told]) {
        if (this.store.hasLoaded(change.seq)) {
          const text = change.joined ? 'conv.group.added' : 'conv.group.removed';
          rows.push({ kind: 'member', key: change.key, label: this.translator.t(text, { name: change.name }) });
        }
      }
      return rows.length > before;
    };
    // The simulated read state follows the live events too, so it does not wait for a reload: the same rule as the
    // server's (lyrveil.persistence.messages), a later character message that is streaming or finished.
    const answeredUpTo = messages.reduce(
      (latest, m) => (m.author === 'character' && STARTED.has(m.status) ? Math.max(latest, m.seq) : latest),
      0,
    );
    let currentDay = '';
    let previous: Message | undefined;
    messages.forEach((message, index) => {
      const changed = addChanges(message.seq);
      const { day, clock } = this.labelsOf(message, locale);
      const newDay = day !== '' && day !== currentDay;
      if (newDay) {
        currentDay = day;
        rows.push({ kind: 'day', key: `day-${day}`, label: this.dayLabel(message.created_at, now, locale) });
      }
      const groupStart = startsGroup(previous, message, newDay || changed);
      previous = message;
      const mine = message.author === 'user';
      const author = this.store.characterOf(message);
      const color = author.place === null ? null : author.place % NAME_COLORS;
      const active = isActive(message);
      const text = active ? (streams[message.id] ?? message.content) : message.content;
      const drawing = isDrawing(message);
      const progress = drawing ? (imageProgress[message.id] ?? null) : null;
      const fraction = progress === null ? null : progressFraction(progress);
      const recording = isRecording(message);
      const waiting = active && text === '' && !recording;
      const noText = lacksTranscript(message) ? noTranscriptReason(message) : null;
      // An image is regenerated from the photo viewer (`lyr-chat-photos`); the text route does not apply to it.
      const newestText = latestReply?.id === message.id && !active && !isPhoto(message);
      rows.push({
        kind: 'message',
        key: message.id,
        message,
        text,
        clock,
        mine,
        name: mine ? this.translator.t('conv.you') : author.name,
        member: group && message.author === 'character' ? { avatarUrl: author.avatarUrl, color } : null,
        waiting,
        afterImage: waitingForImage.has(message.id),
        // A recording without a text has none to correct: it is typed, which is another request (`saveEdit`).
        canEdit: message.author !== 'system' && !active && noText === null,
        canDelete: !active || recording,
        canCompare: newestText,
        canRegenerate: newestText && this.store.authorPresent(message),
        canExplain: message.author === 'character' && message.kind === 'text' && !active && message.status !== 'failed',
        canRemember: message.author !== 'system' && !active && message.status !== 'failed' && message.content.trim() !== '',
        canListen: this.speech.offeredOn(message),
        isLast: index === messages.length - 1,
        groupStart,
        // The character has not read a recording that has no text, whatever it wrote after it.
        read:
          mine &&
          (message.read_state === 'read' || (message.seq < answeredUpTo && (!recording || message.status === 'complete'))),
        image:
          typeof message.image_id === 'string'
            ? { id: message.image_id, thumbnailUrl: imageThumbnailUrl(message.image_id) }
            : null,
        drawing,
        progress,
        percent: fraction === null ? null : Math.round(fraction * 100),
        canStop: active && typeof message.job_id === 'string' && imageProgress[message.id]?.phase !== 'saving',
        stopping: stopping.has(message.id),
        sound: waiting ? null : voiceView(message),
        transcribing: recording && active && noText === null,
        noText,
        canRepeat: canTranscribeAgain(message),
        offersModel: noText === 'conv.voice.noText.noModel' && transcriptionMissing !== null,
      });
    });
    addChanges(Infinity);
    return rows;
  });

  /**
   * The span of `rows` to draw, or null while the list is short enough to draw whole (`VIRTUAL_FROM`). While the
   * screen follows the bottom the window is the bottom, whatever the last scroll event said.
   */
  private readonly span = computed(() => {
    const rows = this.rows();
    this.heightsVersion();
    if (rows.length < VIRTUAL_FROM) {
      return null;
    }
    const top = this.follow() ? Infinity : this.listScroll();
    return virtualWindow(rows.length, (index) => this.heightOf(rows[index]), top, this.viewport(), OVERSCAN_PX);
  });
  /** The rows in the DOM: all of them for a short list, the window of them for a long one. */
  protected readonly shownRows = computed(() => {
    const span = this.span();
    return span === null ? this.rows() : this.rows().slice(span.start, span.end);
  });
  /** The heights, in pixels, of the spacers that stand in for the rows above and below the window. */
  protected readonly spaceBefore = computed(() => Math.max(0, (this.span()?.before ?? 0) - this.rowGap));
  protected readonly spaceAfter = computed(() => Math.max(0, (this.span()?.after ?? 0) - this.rowGap));

  /** The current match of the find bar is in the list. It turns true in the change that brings its page in. */
  private readonly matchLoaded = computed(() => {
    const seq = this.find.current();
    return seq !== null && this.store.hasLoaded(seq);
  });
  /** The history is loading back to the current match. */
  protected readonly loadingMatch = computed(
    () => this.find.current() !== null && !this.matchLoaded() && this.store.loadingOlder(),
  );

  /** What was sent and is not confirmed. A recording has its sound, and the share of it that has left as a percentage. */
  protected readonly pending = computed(() =>
    this.store.pending().map((entry) => ({
      ...entry,
      sound: entry.voice === undefined ? null : takeView(entry.clientMessageId, entry.voice.take),
      percent: entry.voice === undefined ? 0 : Math.round(entry.voice.sent * 100),
    })),
  );
  /** The first pending message starts a run unless the last row is a message of the user too. */
  protected readonly pendingStartsGroup = computed(() => {
    const last = this.rows().at(-1);
    return last?.kind !== 'message' || !last.mine;
  });

  /** The selected message's row while it is still in the list, and the actions the selection bar offers for it. */
  private readonly selectedRow = computed(() => {
    const key = this.selected();
    const row = key === null ? undefined : this.rows().find((candidate) => candidate.key === key);
    return row?.kind === 'message' ? row : null;
  });
  protected readonly selectionTools = computed<SelectionTools | null>(() => {
    const row = this.selectedRow();
    return row === null ? null : toolsOf(row);
  });

  /** The id of the message being edited, so focus follows the editor opening and closing, not each keystroke. */
  private readonly editingId = computed(() => this.editing()?.id ?? null);

  constructor() {
    // The sounds of the chat: nothing here calls them, so they are created here.
    inject(ChatCues);
    // Ctrl+F inside the chat opens the find bar (or returns to its field when it is already open).
    let seenFindRequests = this.shortcuts.findRequests();
    effect(() => {
      const requests = this.shortcuts.findRequests();
      untracked(() => {
        if (requests === seenFindRequests) {
          return;
        }
        seenFindRequests = requests;
        this.openFind();
      });
    });
    // The current match scrolls into view, which also ends following the bottom. When it is not loaded the history first
    // loads back to it, and the effect runs again once it has. A step runs it too, so a match the reader scrolled away
    // from comes back and a load that failed is tried again. With no match to reach, a load under way ends early.
    effect(() => {
      const seq = this.find.current();
      const loaded = this.matchLoaded();
      this.find.steps();
      untracked(() => {
        const backTo = seq === null || loaded ? null : Math.max(1, seq - FIND_CONTEXT);
        void this.store.loadBackTo(backTo, (merge) => this.keepPlace(merge));
        if (seq !== null && loaded) {
          this.reveal(seq);
        }
      });
    });
    // Drawn rows are measured after every render, so a virtual list knows the real height of what it has drawn.
    afterEveryRender(() => this.measure());
    // Two changes reach the scroller without a render, so the measuring above does not see them:
    //   - the on-screen keyboard, a rotation or a resized window changes its height: the virtual list gets the new
    //     height, and a reader at the bottom stays at the newest message instead of seeing it slide under the composer;
    //   - a photo that finishes loading grows its bubble: the rows are measured again, and a reader at the bottom stays
    //     there. On a phone the photos arrive after the chat has opened, and would otherwise leave it halfway up.
    effect((onCleanup) => {
      const element = this.scroller()?.nativeElement;
      if (element === undefined) {
        return;
      }
      const keepAtBottom = (): void => {
        if (this.follow()) {
          this.scrollToBottom();
        }
      };
      // `load` does not bubble, so the scroller listens in the capture phase for every image inside it.
      const imageLoaded = (event: Event): void => {
        if (event.target instanceof HTMLImageElement) {
          this.measure();
          keepAtBottom();
        }
      };
      element.addEventListener('load', imageLoaded, true);
      let observer: ResizeObserver | undefined;
      if (typeof ResizeObserver !== 'undefined') {
        let height = element.clientHeight;
        observer = new ResizeObserver(() => {
          if (element.clientHeight === height) {
            return;
          }
          height = element.clientHeight;
          this.viewport.set(height);
          keepAtBottom();
        });
        observer.observe(element);
      }
      onCleanup(() => {
        element.removeEventListener('load', imageLoaded, true);
        observer?.disconnect();
      });
    });
    // Opening the editor puts the caret at the end of the text; closing it returns focus to the composer.
    let wasEditing = false;
    effect(() => {
      const editing = this.editingId() !== null;
      untracked(() => {
        if (editing) {
          afterNextRender(
            () => {
              const field = this.editor()?.nativeElement;
              field?.focus();
              field?.setSelectionRange(field.value.length, field.value.length);
            },
            { injector: this.injector },
          );
        } else if (wasEditing) {
          this.returnToComposer();
        }
        wasEditing = editing;
      });
    });
    // A reply that finishes is announced once, whole. Streaming text is not (the log is `aria-live="off"`), and the
    // history that is on screen when the chat opens is not news, so the first loaded state only sets the baseline. Nor is
    // an earlier reply when the last one is deleted or written again, or the version that a stopped new one gives back.
    effect(() => {
      const loading = this.store.loading();
      const replies = this.store.messages().filter((message) => message.author === 'character');
      const latest = replies.filter((message) => message.status === 'complete').at(-1);
      untracked(() => {
        if (loading) {
          return;
        }
        const last = this.announcedReply;
        if (last === undefined) {
          this.announcedReply = latest ?? null;
          return;
        }
        const written = this.rewriting;
        this.rewriting = replies.find((message) => message.id === last?.id && isActive(message))?.active_variant_id ?? null;
        if (
          latest !== undefined &&
          (last === null || latest.seq > last.seq || (written !== null && latest.active_variant_id === written))
        ) {
          this.announcedReply = latest;
          const { name } = this.store.characterOf(latest);
          const text = latest.content.trim() !== '' ? latest.content : this.imageAlt(name);
          this.announcer.announce(this.translator.t('conv.announce.reply', { name, text }));
        }
      });
    });
    // The offer of a photo is news when it comes, and not when the chat opens with it.
    let offered: string | null | undefined;
    effect(() => {
      const loading = this.store.loading();
      const proposal = this.store.proposal();
      untracked(() => {
        if (loading) {
          offered = undefined;
          return;
        }
        if (proposal !== null && offered !== undefined && proposal.id !== offered) {
          const { name } = this.store.character(null);
          this.announcer.announce(this.translator.t('conv.proposal.arrived', { name, scene: proposal.scene }));
        }
        offered = proposal?.id ?? offered ?? null;
      });
    });
    // The end of a stop is announced once the store no longer waits for it: the message left the chat, kept the words
    // it had, or shows an earlier version again. One that came out whole is announced above; a failed one says why.
    effect(() => {
      const stopping = this.store.stopping();
      untracked(() => {
        for (const [id, before] of this.ending) {
          if (stopping.has(id)) {
            continue;
          }
          this.ending.delete(id);
          const now = this.store.messages().find((message) => message.id === id);
          if (now === undefined || now.status === 'interrupted' || now.active_variant_id !== before.active_variant_id) {
            this.announcer.announce(this.translator.t(before.kind === 'text' ? 'conv.stopped.reply' : 'conv.stopped.image'));
          }
        }
      });
    });
    // A recording that gets its text, or ends without one, is told once: it can take a while, and the log is not live.
    effect(() => {
      const recordings = this.store.messages().filter(isRecording);
      untracked(() => {
        for (const recording of recordings) {
          if (recording.status === 'queued' && !lacksTranscript(recording)) {
            this.untranscribed.add(recording.id);
          } else if (this.untranscribed.delete(recording.id)) {
            this.announcer.announce(
              recording.status === 'complete'
                ? this.translator.t('conv.announce.transcript', { text: recording.content })
                : this.translator.t(noTranscriptReason(recording)),
            );
          }
        }
      });
    });
    // A sound ends with what shows it: a deleted message, another chat, another screen. The player serves the whole app,
    // so only a sound that this screen has shown is stopped.
    let heard: string | null = null;
    effect(() => {
      const current = this.player.current();
      const shown =
        current !== null &&
        (this.store.messages().some((message) => message.voice?.id === current) ||
          this.store.pending().some((entry) => entry.clientMessageId === current) ||
          this.voice.preview()?.id === current);
      untracked(() => {
        if (shown) {
          heard = current;
        } else if (heard !== null) {
          this.player.stop(heard);
          heard = null;
        }
      });
    });
    // Once the bar has gone the caret returns to the composer, whatever became of the recording. In a chat that has just
    // opened the focus stays where it is.
    let recordingIn = '';
    effect(() => {
      const busy = this.voice.mode() !== 'none';
      untracked(() => {
        const id = this.conversationId();
        if (busy) {
          recordingIn = id;
        } else if (recordingIn !== '') {
          this.emptiedAt = Date.now();
          if (recordingIn === id) {
            afterNextRender(() => this.returnToComposer(), { injector: this.injector });
          }
          recordingIn = '';
        }
      });
    });
    // The details page of a phone covers the bar, and the microphone is on only where it can be seen.
    effect(() => {
      if (this.details.page()) {
        untracked(() => this.voice.leave());
      }
    });
    // The microphone and **Ascolta** are there or not in the chat that opens, and once a speech model has arrived.
    effect(() => {
      this.conversationId();
      this.downloads.missingSpeech();
      untracked(() => void this.abilities.refresh());
    });
    const destroy = inject(DestroyRef);
    destroy.onDestroy(() => {
      if (heard !== null) {
        this.player.stop(heard);
      }
    });
    destroy.onDestroy(watchMedia(LIST_QUERY, (matches) => this.listBeside.set(matches)));
    destroy.onDestroy(
      watchMedia(SELECT_QUERY, (matches) => {
        this.pressSelects.set(matches);
        this.selected.set(null);
      }),
    );
    // The details follow the chat and the URL: `/chats/:id/details` is their page on phones and opens them elsewhere.
    effect(() => {
      const id = this.conversationId();
      const conversation = this.store.conversation();
      // Until the new chat has loaded, the store still holds the previous one, whose character is not this chat's.
      const character = conversation?.id === id ? conversation.character_id : null;
      const present = this.store.group().map((member) => member.character_id);
      untracked(() => this.details.follow(id, character, present));
    });
    this.router.events
      .pipe(
        filter((event): event is NavigationEnd => event instanceof NavigationEnd),
        takeUntilDestroyed(),
      )
      .subscribe((event) => this.followUrl(event.urlAfterRedirects));
    effect(() => {
      const id = this.conversationId();
      untracked(() => {
        this.announcedReply = undefined;
        this.rewriting = null;
        this.ending.clear();
        this.untranscribed.clear();
        this.heights.clear();
        this.listScroll.set(0);
        this.follow.set(true);
        this.closeFind(false);
        this.selected.set(null);
        this.directionDialog()?.close();
        this.rememberedText.set('');
        this.draft.set(loadDraft(id));
        this.voice.follow(id);
        this.followUrl(this.router.url);
        void this.store.open(id);
      });
    });
    // Reading: once the newest finished reply is on screen the chat counts as read, so its unread count clears in the
    // list. A reply that arrives while the tab is hidden is marked when the tab is shown again (`becameVisible`).
    effect(() => {
      this.store.newestFinishedReply();
      untracked(() => void this.store.markRead());
    });
    // New rows, a growing reply, a pending message and the offer of a photo scroll into view while the user stays at the
    // bottom.
    effect(() => {
      this.rows();
      this.store.pending();
      this.store.proposal();
      if (this.follow()) {
        afterNextRender(() => this.scrollToBottom(), { injector: this.injector });
      }
    });
  }

  /**
   * **Personaggi del gruppo** in the header's menu: the details, where every character of the group has a button. A
   * drawer and the page of a phone take the focus as they open; a docked column, maybe there already, gets it here.
   */
  protected showPeople(): void {
    this.details.open('profile');
    if (this.details.mode() === 'docked') {
      afterNextRender(() => this.detailsShown()?.focusPeople(), { injector: this.injector });
    }
  }

  /**
   * **Cerca** in the details: they close and the find bar opens. A docked column stays beside it; the drawer first
   * returns the focus to **Dettagli**; the page first goes back to the chat, after which the shell focuses the heading.
   */
  protected findFromDetails(): void {
    const mode = this.details.mode();
    if (mode === 'page') {
      this.findAfterPage = true;
      this.details.close();
      return;
    }
    if (mode === 'drawer') {
      this.details.close();
    }
    afterNextRender(() => this.openFind(), { injector: this.injector });
  }

  private followUrl(url: string): void {
    const details = isDetailsUrl(url);
    this.details.followUrl(this.conversationId(), details);
    if (!details && this.findAfterPage) {
      this.findAfterPage = false;
      afterNextRender(() => this.openFind(), { injector: this.injector });
    }
  }

  protected onScroll(): void {
    const element = this.scroller()?.nativeElement;
    if (element === undefined) {
      return;
    }
    this.follow.set(element.scrollHeight - element.scrollTop - element.clientHeight <= BOTTOM_SLACK_PX);
    this.readViewport(element);
    if (element.scrollTop <= TOP_SLACK_PX && this.store.hasOlder()) {
      this.older();
    }
  }

  /** Loads the next older page and keeps the message the user was reading where it was. */
  protected older(): void {
    this.follow.set(false);
    void this.store.loadOlder((merge) => this.keepPlace(merge));
  }

  /**
   * Runs `merge`, which puts older messages in front of the list, and keeps what the reader sees where it is. Nothing
   * below it changes, so its distance from the bottom is what stays the same. A reader at the bottom is left to the
   * screen, which follows it.
   *
   * The place is read here, not when the load began, because a jump can load for seconds and the reader goes on
   * scrolling. `merge` changes signals only, so until the next render the DOM is still the list the reader sees.
   */
  private keepPlace(merge: () => void): void {
    const scroller = this.scroller()?.nativeElement;
    const list = this.list()?.nativeElement;
    if (scroller === undefined || list === undefined || this.follow()) {
      merge();
      return;
    }
    if (this.span() === null) {
      // The merge can make this list virtual, and its place is then counted in the heights of the rows drawn so far.
      this.recordHeights(list);
    }
    this.readViewport(scroller);
    const fromBottom = scroller.scrollHeight - scroller.scrollTop;
    // The same distance in the measure of a virtual list, where the rows that are not drawn have assumed heights.
    const listFromBottom = this.listHeight() - this.listScroll();
    // The next render draws the rows around the place.
    const moveWindow = (): void => this.listScroll.set(Math.max(0, this.listHeight() - listFromBottom));
    merge();
    moveWindow();
    afterNextRender(
      () => {
        if (this.span() === null) {
          scroller.scrollTop = scroller.scrollHeight - fromBottom;
          return;
        }
        // Again, because `measure` has just replaced the assumed heights of the older rows that were drawn, and a scroll
        // event before this render may have moved the window back to a position of the shorter list.
        moveWindow();
        scroller.scrollTop = this.listOffset(scroller) + this.listScroll();
      },
      { injector: this.injector },
    );
  }

  /** Sends the composer's text; the composer only asks when the text is not blank and within the limit. */
  protected submit(): void {
    const text = this.draft();
    if (text.trim() === '' || text.length > MAX_MESSAGE_CHARS) {
      return;
    }
    this.draft.set('');
    saveDraft(this.conversationId(), '');
    this.emptiedAt = Date.now();
    this.voice.dismiss();
    this.follow.set(true);
    void this.store.send(text);
    this.returnToComposer();
  }

  /** **Fai parlare**: the character writes now, at the end of the chat, and answers the last message of the user. */
  protected letSpeak(characterId: string): void {
    this.follow.set(true);
    this.returnToComposer();
    void this.store.letSpeak(characterId);
  }

  /** The microphone of the composer. The second of two quick taps on **Invia** or on the bin starts nothing. */
  protected record(): void {
    if (Date.now() - this.emptiedAt >= SECOND_TAP_MS) {
      void this.voice.record();
    }
  }

  /**
   * ArrowUp in the empty composer opens the editor of the user's latest editable message (docs/frontend.md, Keyboard)
   * and keeps the caret from moving; without such a message the key does what it always does.
   */
  protected editLast(event: KeyboardEvent): void {
    const last = [...this.rows()].reverse().find((row) => row.kind === 'message' && row.mine && row.canEdit && row.text !== '');
    if (last?.kind === 'message') {
      event.preventDefault();
      this.startEdit(last.message);
    }
  }

  /** Opens the find bar, or returns to its field when it is already open (Ctrl+F, **Cerca nella chat**). */
  protected openFind(): void {
    this.selected.set(null);
    this.find.show();
    afterNextRender(() => this.finder()?.focus(), { injector: this.injector });
  }

  /**
   * A long press selects the message for the selection bar, when the message offers any action. While the finger is
   * still down, the browser's own long-press handling (a synthetic right mousedown before `contextmenu`) can move the
   * focus to the page after the bar took it, so the bar takes it again once the pointer is released.
   */
  protected select(row: MessageRow, event: LongPressEvent): void {
    const tools = toolsOf(row);
    if (this.editing()?.id !== row.message.id && Object.values(tools).some(Boolean)) {
      this.selected.set(row.key);
      if (event.held) {
        afterRelease(() => this.header()?.focusSelection());
      }
    }
  }

  protected clearSelection(): void {
    this.selected.set(null);
  }

  /** An action of the selection bar runs on the selected message, and the selection ends. */
  protected runSelection(action: SelectionAction): void {
    const row = this.selectedRow();
    this.selected.set(null);
    if (row === null) {
      return;
    }
    if (action === 'copy') {
      void this.copy(row.text);
    } else if (action === 'listen') {
      void this.speech.ask(row.message);
    } else if (action === 'edit') {
      this.startEdit(row.message);
    } else if (action === 'regenerate') {
      void this.store.regenerate(row.message);
    } else if (action === 'why') {
      // Once the bar has gone and the header has the focus, so that the sheet gives it back there when it closes.
      afterNextRender(() => this.why().open(row.message), { injector: this.injector });
    } else if (action === 'remember') {
      afterNextRender(() => this.rememberDialog().open(row.message), { injector: this.injector });
    } else {
      this.askDelete(row.message);
    }
  }

  /** Asks for the sound of `message`. The button leaves once it is being made, so the composer takes the focus. */
  protected listen(message: Message): void {
    this.returnToComposer();
    void this.speech.ask(message);
  }

  /**
   * A direction picked in the selection bar, for the selected reply. The selection ends, unless the user writes the
   * direction: then it stays until the new version is asked for, so a dialog that is only closed returns to it.
   */
  protected directSelection(picked: PickedDirection): void {
    const row = this.selectedRow();
    if (picked !== 'own') {
      this.selected.set(null);
    }
    if (row !== null) {
      this.regenerateWith(row.message, picked);
    }
  }

  /**
   * Asks for a new version of `message` with a ready direction, or opens the line in which the user writes one. The menu
   * leaves with the tools of a reply that is waited for, so the focus goes back to the composer at once.
   */
  protected regenerateWith(message: Message, picked: PickedDirection): void {
    if (picked === 'own') {
      this.directionDialog()?.open(message);
      return;
    }
    this.returnToComposer();
    void this.store.regenerate(message, { choice: picked });
  }

  /** The new version was asked for in the dialog: once it has closed, the focus goes to the composer. */
  protected directionAsked(): void {
    this.selected.set(null);
    afterNextRender(() => this.returnToComposer(), { injector: this.injector });
  }

  /**
   * Esc leaves the selection, then the find bar, then the editor, then a delete confirmation. A dialog handles its own
   * Esc, and so does an open popover menu, which closes itself.
   */
  protected escape(event: Event): void {
    const inDialog = event.target instanceof Element && event.target.closest('dialog') !== null;
    if (event.defaultPrevented || inDialog || hasOpenPopover()) {
      return;
    }
    if (this.selected() !== null) {
      this.selected.set(null);
    } else if (this.find.open()) {
      this.closeFind(true);
    } else if (this.editing() !== null) {
      this.cancelEdit();
    } else if (this.confirmingDelete() !== null) {
      this.cancelDelete();
    }
  }

  /** Closes the find bar and forgets its text; `refocus` returns the caret to the composer. */
  protected closeFind(refocus: boolean): void {
    this.find.close();
    if (refocus) {
      this.returnToComposer();
    }
  }

  protected typed(text: string): void {
    this.voice.dismiss();
    this.draft.set(text);
    saveDraft(this.conversationId(), text);
  }

  /** The tab was shown again: replies that arrived while it was hidden are now read, and voice messages may work now. */
  protected becameVisible(): void {
    void this.store.markRead();
    if (document.visibilityState !== 'hidden' && !(this.abilities.canRecord() && this.abilities.canSpeak())) {
      void this.abilities.refresh();
    }
  }

  protected startEdit(message: Message): void {
    this.confirmingDelete.set(null);
    this.editing.set({ id: message.id, text: message.content });
  }

  protected editTyped(event: Event): void {
    const current = this.editing();
    if (current !== null) {
      this.editing.set({ ...current, text: (event.target as HTMLTextAreaElement).value });
    }
  }

  protected cancelEdit(): void {
    this.editing.set(null);
  }

  /** Saves the editor. For a recording without a text it is the text, and sends the message again at the end. */
  protected async saveEdit(message: Message): Promise<void> {
    const current = this.editing();
    if (current === null || current.text.trim() === '') {
      return;
    }
    const typed = lacksTranscript(message);
    if (await (typed ? this.store.transcribe(message, current.text) : this.store.edit(message, current.text))) {
      this.editing.set(null);
      if (typed) {
        this.follow.set(true);
      }
    }
  }

  /**
   * **Trascrivi di nuovo**. The message moves to the end of the chat and the control leaves with it, so the focus goes
   * back to the composer at once.
   */
  protected async repeat(message: Message): Promise<void> {
    this.returnToComposer();
    if (await this.store.transcribe(message)) {
      this.follow.set(true);
    }
  }

  /** **Scarica il modello**: the license and the size of the model that transcribes, then its download. */
  protected getModel(): void {
    const model = this.transcriptionMissing();
    if (model !== null) {
      this.modelDialog().open([model.id]);
    }
  }

  /** The download is open and the shell shows it. The dialog has closed, so the focus goes to the composer. */
  protected downloadStarted(): void {
    afterNextRender(() => this.returnToComposer(), { injector: this.injector });
  }

  /** The user closed the help of the microphone. The bar that had the focus before it is gone. */
  protected helpClosed(): void {
    afterNextRender(() => this.returnToComposer(), { injector: this.injector });
  }

  /** The edit warning applies to any message that is not the newest one. */
  protected isOlder(message: Message): boolean {
    return this.store.messages().at(-1)?.id !== message.id;
  }

  protected askDelete(message: Message): void {
    this.editing.set(null);
    this.confirmingDelete.set(message.id);
  }

  protected cancelDelete(): void {
    this.confirmingDelete.set(null);
  }

  /**
   * **Ferma**: stops the reply, the drawing or the transcription the message waits for. A screen reader hears that a
   * running one is stopping, and then how each one ended. The control leaves with what it stops, so the focus goes back
   * to the composer at once. The second of two quick taps on the **Sì** of an offered photo stops nothing, and gives the
   * focus back too: a space typed after it would press the control.
   */
  protected async stop(message: Message): Promise<void> {
    this.returnToComposer();
    if (Date.now() - this.acceptedAt < SECOND_TAP_MS) {
      return;
    }
    // A stopped transcription says so itself, as the reason why the recording has no text.
    if (!isRecording(message)) {
      this.ending.set(message.id, message);
    }
    if ((await this.store.stop(message)) === 'stopping') {
      this.announcer.announce(this.translator.t('conv.stopping'));
    }
  }

  /**
   * **Sì** or **No** under the photo that the character offers. The two buttons leave with the offer, so the focus then
   * goes to the composer; an offer that stays, because the queue is full, keeps it.
   */
  protected async answerProposal(yes: boolean): Promise<void> {
    const id = this.conversationId();
    const answered = await this.store.answerProposal(yes);
    if (id !== this.conversationId()) {
      return;
    }
    if (answered && yes) {
      this.acceptedAt = Date.now();
      this.follow.set(true);
    }
    if (this.store.proposal() === null) {
      this.returnToComposer();
    }
  }

  /** The viewer closed with the photo it regenerates, and the thumbnail that opened it is gone: back to the composer. */
  protected photoRedrawn(): void {
    afterNextRender(() => this.returnToComposer(), { injector: this.injector });
  }

  protected async confirmDelete(message: Message): Promise<void> {
    this.confirmingDelete.set(null);
    await this.store.remove(message);
  }

  /** Copies the text; a browser that refuses the clipboard just shows no confirmation. */
  protected async copy(text: string): Promise<void> {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      return;
    }
    this.copied.set(true);
    setTimeout(() => this.copied.set(false), 2500);
  }

  /** **Ricorda questo** is done: a banner says how it went, and so does the live region. */
  protected showRemembered(text: string): void {
    clearTimeout(this.rememberedTimer);
    this.rememberedText.set(text);
    this.rememberedTimer = setTimeout(() => this.rememberedText.set(''), REMEMBERED_MS);
    this.announcer.announce(text);
  }

  protected alternativeLabel(index: number, count: number): string {
    return this.translator.t('conv.alt.position', { index: index + 1, count });
  }

  /**
   * Asks for a photo the way one asks a person (ADR 0054): an empty composer gets "Mi mandi una foto?", ready to be
   * completed and sent; text already typed is kept. The request detector of the backend reads the sent message, so
   * the chat only ever holds ordinary messages.
   */
  protected askForPhoto(): void {
    if (this.draft().trim() === '') {
      const text = this.translator.t('conv.image.ask');
      this.draft.set(text);
      saveDraft(this.conversationId(), text);
    }
    // After the render the field holds the new text, so the caret can go after it.
    afterNextRender(() => this.composer()?.focus(true), { injector: this.injector });
  }

  protected phaseText(progress: ImageProgress): string {
    return this.translator.t(PHASE_TEXT[progress.phase]);
  }

  /** What **Ferma** stops, in words: the visible label is the same for all. */
  protected stopLabel(row: MessageRow): string {
    if (row.transcribing) {
      return this.translator.t('conv.voice.stopTranscript');
    }
    return this.translator.t(row.message.kind === 'text' ? 'conv.stop.reply' : 'conv.stop.image');
  }

  protected stepText(progress: ImageProgress): string {
    return this.translator.t('conv.image.step', { value: progress.value ?? 0, max: progress.max ?? 0 });
  }

  protected imageAlt(name: string): string {
    return this.translator.t('conv.image.alt', { name });
  }

  protected typingLabel(name: string): string {
    return this.translator.t(this.store.recording() ? 'conv.recording' : 'conv.typing', { name });
  }

  /**
   * After a send, an edit, the find bar, the language notice or a direction, the next message is typed in the composer.
   * With a mouse and keyboard the caret goes back into it. On a touch screen the composer lets go of the caret instead,
   * so the on-screen keyboard closes and the reply has the whole screen; a tap on the field opens it again
   * (docs/frontend.md, screen 2). While a recording stands in for the composer, its bar takes the focus.
   */
  protected returnToComposer(): void {
    const bar = this.recorderBar();
    if (bar !== undefined) {
      bar.focus();
    } else if (matchesMedia(TOUCH_QUERY)) {
      this.composer()?.release();
    } else {
      this.composer()?.focus();
    }
  }

  private scrollToBottom(): void {
    const element = this.scroller()?.nativeElement;
    if (element !== undefined) {
      element.scrollTop = element.scrollHeight;
    }
  }

  /** The separator text: **Oggi**, **Ieri**, or the weekday, day and month. */
  private dayLabel(iso: string, now: Date, locale: string): string {
    const relative = relativeDay(iso, now);
    if (relative === 'today') {
      return this.translator.t('conv.day.today');
    }
    return relative === 'yesterday' ? this.translator.t('conv.day.yesterday') : formatDayLabel(iso, now, locale);
  }

  /** The day key, clock and locale of `message`, computed once per message object and locale. */
  private labelsOf(message: Message, locale: string): { day: string; clock: string } {
    const known = this.labels.get(message);
    if (known !== undefined && known.locale === locale) {
      return known;
    }
    const made = { locale, day: dayKey(message.created_at), clock: formatClock(message.created_at, locale) };
    this.labels.set(message, made);
    return made;
  }

  /** The height a row takes in the list: what was measured when it was drawn, or an estimate before. */
  private heightOf(row: LineRow | MessageRow | undefined): number {
    if (row === undefined) {
      return 0;
    }
    return this.heights.get(row.key) ?? (row.kind === 'message' ? ESTIMATE_MESSAGE_PX : ESTIMATE_LINE_PX);
  }

  /** The height of the whole list, drawn or not, as `virtualWindow` counts it. */
  private listHeight(): number {
    const rows = this.rows();
    return offsetOf(rows.length, (position) => this.heightOf(rows[position]));
  }

  /** Where the message list starts inside the scroller, in pixels from the scroller's scrollable top. */
  private listOffset(scroller: HTMLElement): number {
    const list = this.list()?.nativeElement;
    return list === undefined ? 0 : list.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop;
  }

  /** Records the scroll position and the viewport height that the window of a virtual list is computed from. */
  private readViewport(scroller: HTMLElement): void {
    this.listScroll.set(Math.max(0, scroller.scrollTop - this.listOffset(scroller)));
    this.viewport.set(scroller.clientHeight);
  }

  /**
   * Reads the height of every drawn row of a virtual list (its box, its margins and the gap after it). A row whose
   * height differs from what the window assumed makes the window be computed again; when the list follows the bottom
   * the bottom is scrolled to again, because the rows it just measured moved it. Stops changing once every drawn row
   * has been measured, so it settles instead of looping.
   */
  private measure(): void {
    const scroller = this.scroller()?.nativeElement;
    const list = this.list()?.nativeElement;
    if (scroller === undefined || list === undefined || this.span() === null) {
      return;
    }
    if (this.viewport() !== scroller.clientHeight) {
      this.viewport.set(scroller.clientHeight);
    }
    if (this.recordHeights(list)) {
      this.heightsVersion.update((version) => version + 1);
      if (this.follow()) {
        afterNextRender(() => this.scrollToBottom(), { injector: this.injector });
      }
    }
  }

  /** Records the height of every row in the DOM. Returns whether one of them was unknown or has changed. */
  private recordHeights(list: HTMLElement): boolean {
    this.rowGap = Number.parseFloat(getComputedStyle(list).rowGap) || 0;
    let changed = false;
    for (const element of Array.from(list.querySelectorAll<HTMLElement>(':scope > li[data-row]'))) {
      const key = element.dataset['row'];
      if (key === undefined) {
        continue;
      }
      const style = getComputedStyle(element);
      const margins = (Number.parseFloat(style.marginTop) || 0) + (Number.parseFloat(style.marginBottom) || 0);
      const height = Math.round(element.getBoundingClientRect().height + margins + this.rowGap);
      if (Math.abs((this.heights.get(key) ?? 0) - height) >= 1) {
        this.heights.set(key, height);
        changed = true;
      }
    }
    return changed;
  }

  /**
   * Scrolls the message numbered `seq` to the middle of the viewport, which also ends following the bottom. Does nothing
   * when it is not in the list: it was just deleted, and the search is about to be repeated.
   *
   * Call it from an effect. Effects run before the template of the same change detection, so when the match has just
   * been loaded `rows()` holds it and the DOM is still the shorter list from before. Only the window is moved here,
   * by its signal; the scroller is not touched, because the browser would cut a position beyond the old end down to
   * the bottom, and a scroll event there makes the screen follow the bottom and draw that instead. The render that
   * follows draws the window around the match, and then `centre` scrolls to a row that exists.
   */
  private reveal(seq: number): void {
    const rows = this.rows();
    const index = rows.findIndex((row) => row.kind === 'message' && row.message.seq === seq);
    const row = rows[index];
    if (row === undefined) {
      return;
    }
    this.follow.set(false);
    if (this.span() !== null) {
      const top = offsetOf(index, (position) => this.heightOf(rows[position]));
      this.listScroll.set(Math.max(0, top - (this.viewport() - this.heightOf(row)) / 2));
    }
    this.centre(row.key);
  }

  /**
   * Scrolls the row `key` to the middle of the viewport after the next render, and in a virtual list again after each
   * render that measured new rows or moved the window, at most `turns` times.
   *
   * Once is not enough there. `measure` has just replaced the assumed heights of the rows it found drawn, so the window
   * is computed again; when they are shorter than assumed, rows above the match are drawn for the first time, and each
   * of them pulls the match up. Browsers with scroll anchoring correct that, Safari does not, and a few one-line
   * messages take the match out of a phone's screen. All turns run inside one change detection, before the browser
   * paints and before the reader can scroll, and the window follows the real scroll position in each, so the match
   * stays drawn.
   */
  private centre(key: string, turns = CENTRE_TURNS): void {
    const version = this.heightsVersion();
    afterNextRender(
      () => {
        document.getElementById(`msg-${key}`)?.scrollIntoView?.({ block: 'center' });
        const scroller = this.scroller()?.nativeElement;
        if (scroller === undefined || this.span() === null) {
          return;
        }
        const top = this.listScroll();
        this.readViewport(scroller);
        const settled = this.heightsVersion() === version && Math.abs(this.listScroll() - top) < 1;
        if (!settled && turns > 1) {
          this.centre(key, turns - 1);
        }
      },
      { injector: this.injector },
    );
  }
}

/** The actions a message offers: what its tools and the selection bar show. */
function toolsOf(row: MessageRow): SelectionTools {
  return {
    copy: row.text !== '',
    listen: row.canListen,
    edit: row.canEdit,
    regenerate: row.canRegenerate,
    why: row.canExplain,
    remember: row.canRemember,
    delete: row.canDelete,
  };
}
