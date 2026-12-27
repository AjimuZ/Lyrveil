// Screen 3 of docs/frontend.md: the Character Creator, a Signal Forms editor of the whole card in four tabs.
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  Injector,
  OnInit,
  afterNextRender,
  computed,
  effect,
  inject,
  input,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import { FormField, form, provideSignalFormsConfig } from '@angular/forms/signals';
import { Router, RouterLink } from '@angular/router';

import { ApiError, toApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { MAX_LOST_READS } from '../../core/jobs/job-follower';
import { ObIcon } from '../../shared/ui/icon';
import { AiCardExtras } from './ai-card-extras';
import { AiCardOutcome } from './ai-card-outcome';
import { AiCardSaved } from './ai-card-saved';
import { AiCardStart } from './ai-card-start';
import { AiCardOrigin } from './ai-card.model';
import { AvatarTools } from './avatar-tools';
import { CardActions } from './card-actions';
import { creatorSchema, emptyModel, renderIdentity, toCard, toModel, CreatorModel } from './card-form';
import {
  MAX_AVOIDED,
  MAX_EXAMPLES,
  MAX_EXTRA_TAGS,
  MAX_OUTFIT_TAGS,
  MAX_OUTFITS,
  MAX_RECURRING_EXPRESSIONS,
  MAX_SLOT_TAGS,
} from './card-rules';
import { DraftResult, LOCKABLE_FIELDS, LockableField, QueuedJob, StoredCharacter, Vocabulary } from './card.model';
import { CharactersStore, DraftBase } from './characters-store';
import {
  ADDRESS_EXAMPLE,
  ADDRESS_OPTIONS,
  EMOJI_EXAMPLE,
  EMOJI_OPTIONS,
  EXPRESSIVENESS_OPTIONS,
  FORMALITY_OPTIONS,
  FREQUENCY_OPTIONS,
  LENGTH_OPTIONS,
  LOCK_LABEL,
  NARRATION_EXAMPLE,
  NARRATION_OPTIONS,
  SEED_NOTE,
  SEED_OPTIONS,
  SUBJECT_FOR_GENDER,
  SUBJECT_OPTIONS,
  TRAIT_OPTIONS,
} from './creator-options';
import { DescribeCharacter } from './describe-character';
import { LocalDraft, clearDraft, readDraft, writeDraft } from './draft-storage';
import { FieldMark, FieldShell } from './field-shell';
import { HasUnsavedChanges } from './leave-guard';
import { LookFromPicture } from './look-from-picture';
import { LookReading, appliedText, lookWords, stillProposed, withLook } from './look-reading';
import { OWN_IMAGE, PortraitDraft, RunningPortrait, portraitLook } from './portrait-draft';
import { PortraitPanel } from './portrait-panel';
import { StyleChoice } from './style-choice';
import { TagPicker } from './tag-picker';
import { fieldLabelKey } from './version-diff';
import { RenderStyle } from '../chats/chats.model';
import { GENDER_OPTIONS, LANGUAGE_OPTIONS } from '../chats/new-chat-dialog';

export type CreatorTab = 'identity' | 'personality' | 'communication' | 'appearance';

type Phase = 'loading' | 'ready' | 'failed';
/** What the text model writes for the form: nothing asked, a job queued or running, its result on show, or a refusal. */
type AssistState = 'idle' | 'waiting' | 'ready' | 'failed';
/** What the last assist job writes: a card from a description, a change to the card on show, or its tags alone. */
type AssistTask = 'draft' | 'change' | 'tags';
/** The form as it was before a draft or the look of a picture changed it, with what goes with its fields. */
interface PreviousForm {
  readonly model: CreatorModel;
  readonly draftJobId: string | null;
  readonly proposed: readonly string[];
  readonly tagsMissing: boolean;
  readonly portrait: string | null;
  /** The user's own image: another one, or the picture of a card, can take its place meanwhile. */
  readonly ownImage: File | null;
  /**
   * The card of another application that its character was written from, when a new character took its place. Null when
   * the character is still the one on show, whose ticks stay as they are.
   */
  readonly replaced: { readonly origin: AiCardOrigin | null } | null;
  readonly followGender: boolean;
  readonly followRegister: boolean;
}
/**
 * The translation that a save queued for the look: still waiting, its tags shown in the form, its tags stored while the
 * form holds unsaved changes, or refused.
 */
type TagsState = 'waiting' | 'shown' | 'stored' | 'failed';
/** Puts the result of a completed assist job in the form. */
type ShowResult = (result: DraftResult, jobId: string) => void;

/** How often the screen reads a job it waits for: the card, and the tags of a saved look. */
export const DRAFT_POLL_MS = 1000;
/** The longest description the server accepts (`POST /characters/drafts`), with the words of a look in it. */
export const MAX_DESCRIPTION_LENGTH = 2000;
/** The colours of the vocabulary that a photograph shows as dyed hair or as contact lenses (ADR 0105). */
const DYED_HAIR: ReadonlySet<string> = new Set(['blue hair', 'green hair', 'pink hair', 'purple hair']);
const LENS_EYES: ReadonlySet<string> = new Set(['yellow eyes', 'red eyes', 'purple eyes']);

/**
 * Creates a character (`/characters/new`) or edits one (`/characters/:id/edit`). The form model is a signal that
 * Signal Forms wraps; the schema of `card-form` validates it with Italian messages. Nothing is sent while a field is
 * invalid. A new character keeps a local draft in the browser until it is saved, and leaving with unsaved changes asks
 * first (`leaveWithConfirmation`). A refusal from the server stays on the screen with its explanation.
 *
 * A new character opens on one question (`DescribeCharacter`): the server writes a card from the description
 * (`POST /characters/drafts`), whose job the screen reads every DRAFT_POLL_MS until it ends. The card fills the form as
 * soon as it is ready, and its portrait is then drawn (`PortraitDraft`) while the user reads. The form can also be filled
 * by hand. Nothing here is the saved state: the form stays unsaved, the fields the model filled are listed, and only
 * **Salva personaggio** stores the character, with the portrait on show. The draft in the browser also keeps the
 * description, the portraits and a job that still runs, so a page that is left or reloaded goes on from there.
 *
 * The character can start from the card of another application (`AiCardStart`, ADR 0119): the text of the card then takes
 * the place of the description, which can say what the user wants different. The picture of that card is the portrait
 * when the user chose it and the model kept the name. The scenario that the model wrote and the lore of the card are
 * saved after the character, if the user wants them (`AiCardExtras`). Everything else is as for a description. A card
 * that was given to **Importa un personaggio** starts here too, also when the screen is open already.
 *
 * The look can come from a picture (`LookFromPicture`, ADR 0116), whose words and tags `withLook` lays over the form.
 * At the opening question the screen keeps them for the card that comes: the model that writes it is told the words, so
 * that the rest of the card agrees with them, and they go over it before its portrait is asked for. At the top of
 * **Aspetto** they go in at once, and one button puts the previous form back.
 *
 * With a card on show a description can also be a change to it: the server keeps what the card locks, the fields that
 * changed are listed, and one button puts the previous form back, since a model can rewrite a field that nobody
 * mentioned. The style of the pictures stays the one chosen in the form: the model never writes it (ADR 0104). In the
 * realistic style a hair or eye colour that nobody is born with stays possible, with a note of how it will look. The
 * card brings the English tags of its look; when the model could not write them the panel says so and offers to ask for
 * them alone (`POST /characters/drafts/tags`).
 *
 * A create or a save whose look has no tags for its text leaves the server a translation to run when the model is free
 * (ADR 0110). The screen follows it, says how it ended, and shows the new tags unless the form holds unsaved changes:
 * those stay, and the next save keeps the new tags because it names the version the form was filled from.
 *
 * **Aspetto** holds the avatar tools of a stored character; a new one has the portrait panel at the top instead. A save
 * that changes the style suggests a new avatar, since the old one stays.
 * Not delivered here, so no control is drawn for it: the token counter of the examples and the first-chunk warning of
 * the persistent prompt.
 *
 * The header holds the import and export actions of a character file (`lyr-card-actions`, ADR 0073): an imported
 * file becomes a character at once and opens on its own edit screen.
 */
@Component({
  selector: 'lyr-character-creator',
  imports: [
    AiCardOutcome,
    AiCardSaved,
    FormField,
    FieldShell,
    StyleChoice,
    TagPicker,
    TranslatePipe,
    RouterLink,
    ObIcon,
    AvatarTools,
    CardActions,
    DescribeCharacter,
    LookFromPicture,
    PortraitPanel,
  ],
  templateUrl: './character-creator-screen.html',
  styleUrl: './character-creator-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
  providers: [
    AiCardStart,
    PortraitDraft,
    // A touched, invalid control gets the class that draws its red border; the message comes from `lyr-field`.
    provideSignalFormsConfig({
      classes: { 'is-invalid': (binding) => binding.state().touched() && binding.state().invalid() },
    }),
  ],
})
export class CharacterCreatorScreen implements OnInit, HasUnsavedChanges {
  private readonly store = inject(CharactersStore);
  private readonly router = inject(Router);
  private readonly translator = inject(Translator);
  private readonly destroyRef = inject(DestroyRef);
  private readonly injector = inject(Injector);
  private readonly avatarTools = viewChild(AvatarTools);
  private readonly question = viewChild(DescribeCharacter);
  private readonly portraitPanel = viewChild(PortraitPanel);
  protected readonly portraits = inject(PortraitDraft);
  private readonly aiCard = inject(AiCardStart);
  private readonly aiCardExtras = inject(AiCardExtras);

  /** The character to edit, from the route; absent on `/characters/new`. */
  readonly id = input<string>();

  protected readonly tabs: readonly { id: CreatorTab; label: TextKey }[] = [
    { id: 'identity', label: 'creator.tab.identity' },
    { id: 'personality', label: 'creator.tab.personality' },
    { id: 'communication', label: 'creator.tab.communication' },
    { id: 'appearance', label: 'creator.tab.appearance' },
  ];
  protected readonly genders = GENDER_OPTIONS;
  protected readonly languages = LANGUAGE_OPTIONS;
  protected readonly traitOptions = TRAIT_OPTIONS;
  protected readonly formalities = FORMALITY_OPTIONS;
  protected readonly lengths = LENGTH_OPTIONS;
  protected readonly frequencies = FREQUENCY_OPTIONS;
  protected readonly expressiveness = EXPRESSIVENESS_OPTIONS;
  protected readonly addresses = ADDRESS_OPTIONS;
  protected readonly narrations = NARRATION_OPTIONS;
  protected readonly emojis = EMOJI_OPTIONS;
  protected readonly subjects = SUBJECT_OPTIONS;
  protected readonly seedPolicies = SEED_OPTIONS;
  protected readonly lockable = LOCKABLE_FIELDS;
  protected readonly lockLabel = LOCK_LABEL;
  protected readonly limits = {
    slotTags: MAX_SLOT_TAGS,
    extraTags: MAX_EXTRA_TAGS,
    outfitTags: MAX_OUTFIT_TAGS,
    outfits: MAX_OUTFITS,
    examples: MAX_EXAMPLES,
    expressions: MAX_RECURRING_EXPRESSIONS,
    avoided: MAX_AVOIDED,
  } as const;

  protected readonly phase = signal<Phase>('loading');
  protected readonly loadError = signal<ApiError | null>(null);
  protected readonly saveError = signal<ApiError | null>(null);
  protected readonly busy = signal(false);
  protected readonly tab = signal<CreatorTab>('identity');
  protected readonly attempted = signal(false);
  protected readonly notice = signal<'created' | 'saved' | 'unchanged' | 'draft' | null>(null);
  /** True after a save that changed the style of the pictures, until the next save or another character. */
  protected readonly restyled = signal(false);
  protected readonly versionNo = signal<number | null>(null);
  protected readonly fullName = signal('');
  /** True for a character just saved without the picture that was chosen for it. */
  protected readonly withoutPicture = signal(false);

  /** True while a new character is at the opening question, before its form. */
  protected readonly opening = signal(false);
  /** The description of a new character. */
  protected readonly description = signal('');
  /** The look read in a picture there, which goes into every card written from a description until the save. */
  protected readonly pictureLook = signal<LookReading | null>(null);
  /** The longest description that leaves room for that look. */
  protected readonly descriptionLimit = computed(() => MAX_DESCRIPTION_LENGTH - this.withKeptLook('').length);
  /** The job that writes the card of a new character, from its queueing until the screen has seen it end. */
  private readonly cardJobId = signal<string | null>(null);
  /** What the opening question says went wrong; empty when nothing did. */
  protected readonly openingError = computed(() =>
    this.assistTask() === 'draft' && this.assistState() === 'failed' ? this.assistError() : '',
  );

  protected readonly assistLimit = MAX_DESCRIPTION_LENGTH;
  protected readonly assistText = signal('');
  protected readonly assistState = signal<AssistState>('idle');
  /** The draft job as last read, for its queue position and status while the screen waits. */
  protected readonly assistJob = signal<QueuedJob | null>(null);
  /** The Italian reason why the model wrote nothing. */
  protected readonly assistError = signal('');
  /** The card fields the model filled in last, as dotted paths. */
  protected readonly proposed = signal<readonly string[]>([]);
  /** The labels of the proposed fields, once each, in card order; a path without a label is left out. */
  protected readonly proposedLabels = computed(() => {
    const keys = this.proposed()
      .map((path) => fieldLabelKey(path))
      .filter((key) => key !== null);
    return [...new Set(keys)].map((key) => this.translator.t(key)).join(', ');
  });
  /** True while the card in the form has no English tags because the model could not write them. */
  protected readonly tagsMissing = signal(false);
  protected readonly assistTask = signal<AssistTask>('draft');
  /** Whether the form holds a card that a description can change. */
  protected readonly canChange = computed(() => this.id() !== undefined || this.written());
  /**
   * What **Torna alla scheda di prima** puts back; null when no draft replaced a written form and no picture changed
   * the look since the last save.
   */
  protected readonly previous = signal<PreviousForm | null>(null);
  /** What **Aspetto** says of the look that came from a picture; empty once it is no longer about the form on show. */
  protected readonly lookOutcome = signal('');
  /**
   * The job that wrote the tags of the look in the form, a draft or a portrait, so that the server knows which text each
   * of them was written for: a text the user rewrites afterwards gets new ones. Null for a form that no job filled.
   */
  private readonly draftJobId = signal<string | null>(null);
  private pollTimer: ReturnType<typeof setTimeout> | undefined;
  /** Raised whenever the screen asks for another draft or leaves the card it was for, so that an older one stops. */
  private latestAssist = 0;
  /** How many reads of the job in a row got no answer. */
  private lostReads = 0;
  protected readonly tagsState = signal<TagsState | null>(null);
  /** The version that a translation stored its tags as. */
  protected readonly tagsVersionNo = signal(0);
  private tagsTimer: ReturnType<typeof setTimeout> | undefined;
  /** Raised whenever the screen follows another translation or none, so that an older one stops. */
  private latestTags = 0;
  /** The id of the stored character the form holds; undefined for a new one. */
  private shownId: string | undefined;

  protected readonly vocabulary = signal(new Vocabulary([]));
  // A new character speaks the interface language until the user picks another (ADR 0065).
  protected readonly model = signal<CreatorModel>(emptyModel(this.translator.language()));
  protected readonly creatorForm = form(this.model, creatorSchema(() => this.vocabulary(), this.translator), {
    name: 'character',
  });

  /** The form as it was loaded or last saved. */
  private readonly baseline = signal<CreatorModel>(this.model());
  private readonly baselineText = computed(() => JSON.stringify(this.baseline()));
  /** True while the form differs from `baseline`. */
  protected readonly dirty = computed(() => JSON.stringify(this.model()) !== this.baselineText());
  /** True while it differs in more than the style of the pictures, which the opening question sets too. */
  protected readonly written = computed(() => {
    const model = this.model();
    const { renderStyle } = this.baseline().visual;
    return JSON.stringify({ ...model, visual: { ...model.visual, renderStyle } }) !== this.baselineText();
  });
  protected readonly persistentIdentity = computed(() => renderIdentity(this.model().visual));
  protected readonly addressExample = computed(
    () => ADDRESS_EXAMPLE[this.model().communication.addressForm] ?? 'creator.address.example.tu',
  );
  protected readonly narrationExample = computed(
    () => NARRATION_EXAMPLE[this.model().communication.narration] ?? 'creator.narration.example.nessuna',
  );
  protected readonly emojiExample = computed(
    () => EMOJI_EXAMPLE[this.model().communication.emoji] ?? 'creator.emoji.example.raramente',
  );
  protected readonly seedNote = computed(() => SEED_NOTE[this.model().visual.seedPolicy] ?? 'creator.seed.note.random');
  /** True when a picture of the character is a photograph, where the chosen hair colour looks dyed. */
  protected readonly looksDyed = computed(() => {
    const { renderStyle, hairColor } = this.model().visual;
    return renderStyle === 'realistic' && DYED_HAIR.has(hairColor);
  });
  /** True when a picture of the character is a photograph, where the chosen eye colour looks like contact lenses. */
  protected readonly looksLikeLenses = computed(() => {
    const { renderStyle, eyeColor } = this.model().visual;
    return renderStyle === 'realistic' && LENS_EYES.has(eyeColor);
  });

  /** The name for the portrait, as the form holds it. */
  protected readonly portraitName = computed(() => {
    const { firstName, lastName } = this.model().identity;
    return `${firstName} ${lastName}`.trim();
  });
  protected readonly look = computed(() => portraitLook(this.model()));
  /** Whether the form holds what a portrait needs: a name, an adult age and a valid look. */
  protected readonly portraitReady = computed(() => {
    const { identity, visual } = this.creatorForm;
    return identity.firstName().valid() && identity.age().valid() && visual().valid();
  });

  /** The invalid tabs, known once a save was tried or a field of the tab was touched. */
  protected readonly invalidTabs = computed<readonly CreatorTab[]>(() => {
    const f = this.creatorForm;
    const flagged: [CreatorTab, boolean][] = [
      ['identity', f.identity().errorSummary().length > 0],
      ['personality', f.traits().errorSummary().length > 0],
      ['communication', f.communication().errorSummary().length > 0],
      ['appearance', f.visual().errorSummary().length > 0],
    ];
    return flagged.filter(([, invalid]) => invalid).map(([name]) => name);
  });

  // Whether the subject tag and the address form still follow the gender and the register, as long as the user has
  // not chosen them. A stored character starts without the proposals.
  private followGender = true;
  private followRegister = true;

  constructor() {
    // External sync: the draft in the browser follows a new character while it is being made.
    effect(() => {
      const draft: LocalDraft = {
        model: this.model(),
        draftJobId: this.draftJobId(),
        opening: this.opening(),
        description: this.description(),
        pictureLook: this.pictureLook(),
        aiCard: this.aiCard.card(),
        aiCardOrigin: this.aiCard.origin(),
        cardJobId: this.cardJobId(),
        portraits: this.portraits.state(),
      };
      if (this.phase() !== 'ready' || this.id() !== undefined) {
        return;
      }
      const asked = [draft.pictureLook, draft.aiCard, draft.cardJobId].some((kept) => kept !== null);
      if (this.dirty() || asked || draft.description.trim() !== '') {
        writeDraft(draft);
      } else {
        clearDraft();
      }
    });
    // A refusal at the opening question is of the card that was there: another one, or none, starts afresh.
    effect(() => {
      this.aiCard.changes();
      untracked(() => {
        if (this.assistTask() === 'draft' && this.assistState() === 'failed') {
          this.assistState.set('idle');
        }
      });
    });
    // External sync: another character in the address replaces the one on show. The router keeps this screen from one
    // edit address to the next, which is where a file imported in the header opens its new character.
    effect(() => {
      const id = this.id();
      untracked(() => {
        if (this.phase() === 'ready' && id !== undefined && id !== this.shownId) {
          void this.reopen(id);
        }
      });
    });
    // External sync: a card of another application was given to the import. On `/characters/new` the router has nowhere to
    // go, so the screen that is there takes it.
    effect(() => {
      if (this.store.offeredAiCard() !== null && this.phase() === 'ready' && this.id() === undefined) {
        untracked(() => void this.startFromOffered());
      }
    });
    this.destroyRef.onDestroy(() => {
      this.stopAssist();
      this.stopTags();
    });
  }

  async ngOnInit(): Promise<void> {
    try {
      this.vocabulary.set(await this.store.vocabulary());
      const id = this.id();
      if (id !== undefined) {
        await this.openStored(id);
        this.phase.set('ready');
        return;
      }
      const draft = readDraft();
      if (draft === null) {
        this.opening.set(true);
        this.phase.set('ready');
        return;
      }
      await this.openDraft(draft);
      this.phase.set('ready');
      if (draft.cardJobId !== null) {
        this.resumeCard(draft.cardJobId);
      }
      this.takeTags(await this.portraits.resume());
    } catch (failure) {
      this.loadError.set(toApiError(failure));
      this.phase.set('failed');
    }
  }

  /** Takes back the new character that the browser kept, where the user left it. */
  private async openDraft(draft: LocalDraft): Promise<void> {
    this.draftJobId.set(draft.draftJobId);
    this.model.set(draft.model);
    this.description.set(draft.description);
    this.pictureLook.set(draft.pictureLook);
    this.aiCard.restore(draft.aiCard, draft.aiCardOrigin);
    this.opening.set(draft.opening);
    this.notice.set(draft.opening ? null : 'draft');
    await this.portraits.restore(draft.portraits);
  }

  /** Reads the stored character `id` into the form and takes it as the saved state. */
  private async openStored(id: string): Promise<void> {
    const stored = await this.store.load(id);
    this.adopt(toModel(stored.card));
    this.shownId = id;
    this.versionNo.set(stored.current_version_no);
    this.fullName.set(stored.full_name);
    this.followGender = stored.card.visual.subject_tag === '1other';
    this.followRegister = false;
    this.notice.set(this.store.takeCreated(id) ? 'created' : null);
    this.withoutPicture.set(this.store.takeMissingPicture(id));
    void this.followTags(id);
  }

  /** Shows the stored character `id` in place of the previous one, forgetting the previous one's draft and refusals. */
  private async reopen(id: string): Promise<void> {
    this.stopAssist();
    this.stopTags();
    this.phase.set('loading');
    this.saveError.set(null);
    this.restyled.set(false);
    this.assistState.set('idle');
    this.assistJob.set(null);
    this.assistError.set('');
    this.proposed.set([]);
    this.tab.set('identity');
    try {
      await this.openStored(id);
      this.phase.set('ready');
    } catch (failure) {
      this.loadError.set(toApiError(failure));
      this.phase.set('failed');
    }
  }

  hasUnsavedChanges(): boolean {
    // The draft in the browser keeps what the opening question asks, so leaving it loses nothing.
    return this.opening() ? this.written() : this.dirty();
  }

  protected show(tab: CreatorTab): void {
    this.tab.set(tab);
  }

  protected isTabInvalid(tab: CreatorTab): boolean {
    return this.invalidTabs().includes(tab);
  }

  // Row lists. Each change replaces the array, so the form sees a new value.

  protected addTrait(): void {
    this.model.update((m) => ({
      ...m,
      traits: [...m.traits, { category: 'main_trait', description: '', locked: false }],
    }));
  }

  protected removeTrait(index: number): void {
    this.model.update((m) => ({ ...m, traits: m.traits.filter((_, at) => at !== index) }));
  }

  protected toggleTraitLock(index: number): void {
    this.model.update((m) => ({
      ...m,
      traits: m.traits.map((trait, at) => (at === index ? { ...trait, locked: !trait.locked } : trait)),
    }));
  }

  protected addInterest(): void {
    this.model.update((m) => ({ ...m, identity: { ...m.identity, interests: [...m.identity.interests, { text: '' }] } }));
  }

  protected removeInterest(index: number): void {
    this.model.update((m) => ({
      ...m,
      identity: { ...m.identity, interests: m.identity.interests.filter((_, at) => at !== index) },
    }));
  }

  protected addExample(): void {
    this.model.update((m) => ({
      ...m,
      communication: { ...m.communication, examples: [...m.communication.examples, { user: '', character: '' }] },
    }));
  }

  protected removeExample(index: number): void {
    this.model.update((m) => ({
      ...m,
      communication: { ...m.communication, examples: m.communication.examples.filter((_, at) => at !== index) },
    }));
  }

  /** Moves an example by `step` places (-1 up, 1 down); the saved order is the order in the prompt. */
  protected moveExample(index: number, step: -1 | 1): void {
    this.model.update((m) => {
      const examples = [...m.communication.examples];
      const moved = examples[index];
      const other = examples[index + step];
      if (moved === undefined || other === undefined) {
        return m;
      }
      examples[index] = other;
      examples[index + step] = moved;
      return { ...m, communication: { ...m.communication, examples } };
    });
  }

  protected addExpression(): void {
    this.model.update((m) => ({
      ...m,
      communication: {
        ...m.communication,
        recurringExpressions: [...m.communication.recurringExpressions, { text: '' }],
      },
    }));
  }

  protected removeExpression(index: number): void {
    this.model.update((m) => ({
      ...m,
      communication: {
        ...m.communication,
        recurringExpressions: m.communication.recurringExpressions.filter((_, at) => at !== index),
      },
    }));
  }

  protected addAvoided(): void {
    this.model.update((m) => ({
      ...m,
      communication: { ...m.communication, avoid: [...m.communication.avoid, { text: '' }] },
    }));
  }

  protected removeAvoided(index: number): void {
    this.model.update((m) => ({
      ...m,
      communication: { ...m.communication, avoid: m.communication.avoid.filter((_, at) => at !== index) },
    }));
  }

  protected addOutfit(): void {
    this.model.update((m) => ({
      ...m,
      visual: {
        ...m.visual,
        outfits: [...m.visual.outfits, { key: '', label: '', description: '', tags: [] }],
      },
    }));
  }

  protected removeOutfit(index: number): void {
    this.model.update((m) => ({ ...m, visual: { ...m.visual, outfits: m.visual.outfits.filter((_, at) => at !== index) } }));
  }

  protected isLocked(field: LockableField): boolean {
    return this.model().visual.lockedFields.includes(field);
  }

  protected toggleLock(field: LockableField): void {
    this.model.update((m) => ({
      ...m,
      visual: {
        ...m.visual,
        lockedFields: m.visual.lockedFields.includes(field)
          ? m.visual.lockedFields.filter((item) => item !== field)
          : [...m.visual.lockedFields, field],
      },
    }));
  }

  /** The user chose how the character speaks of itself: the subject tag follows, unless it was chosen by hand. */
  protected genderChosen(event: Event): void {
    // The value is read from the control, because the form field may not have taken it yet when this handler runs.
    const proposed = SUBJECT_FOR_GENDER[(event.target as HTMLSelectElement).value];
    if (this.followGender && proposed !== undefined) {
      this.creatorForm.visual.subjectTag().value.set(proposed);
    }
  }

  /** The user chose the register: a formal one proposes *Lei*, unless the form of address was chosen by hand. */
  protected registerChosen(event: Event): void {
    if (this.followRegister && (event.target as HTMLSelectElement).value === 'formale') {
      this.creatorForm.communication.addressForm().value.set('lei');
    }
  }

  /** The user chose the subject tag, so the gender stops proposing one. */
  protected subjectChosen(): void {
    this.followGender = false;
  }

  /** The user chose the form of address, so a formal register stops proposing *Lei*. */
  protected addressChosen(): void {
    this.followRegister = false;
  }

  protected assistInput(event: Event): void {
    this.assistText.set((event.target as HTMLTextAreaElement).value);
  }

  /**
   * Asks for the card of a new character from its description, or from the card of another application that is here. The
   * form shows it when it is ready.
   */
  protected async requestCard(): Promise<void> {
    const description = this.description().trim();
    const cardText = this.aiCard.card()?.text.trim() ?? '';
    if ((description === '' && cardText === '') || this.assistState() === 'waiting') {
      return;
    }
    const base: DraftBase =
      cardText === '' ? {} : { ai_card_text: cardText, language: this.translator.language() };
    this.assistTask.set('draft');
    await this.ask(
      () => this.store.startDraft(this.withKeptLook(description), base),
      (result, jobId) => this.showDraft(result, jobId),
    );
  }

  /** `description` as the model reads it: with the look of the picture, if any, on a line of its own. */
  private withKeptLook(description: string): string {
    const kept = this.pictureLook();
    return kept === null
      ? description
      : `${description}\n\n${this.translator.t('look.forCard', { words: lookWords(kept) })}`;
  }

  /** Follows the job that was writing the card when the page was left. */
  private resumeCard(jobId: string): void {
    this.stopAssist();
    this.assistTask.set('draft');
    this.assistState.set('waiting');
    this.cardJobId.set(jobId);
    void this.readDraft(jobId, (result, id) => this.showDraft(result, id), this.latestAssist);
  }

  /** Stops what the model is writing, if anything. The words of the user stay. */
  protected cancelAssist(): void {
    if (this.assistState() !== 'waiting') {
      return;
    }
    const jobId = this.cardJobId() ?? this.assistJob()?.id;
    this.stopAssist();
    this.cardJobId.set(null);
    this.assistState.set('idle');
    if (jobId !== undefined) {
      this.store.cancelJob(jobId);
    }
  }

  /** Leaves the opening question for the form, to fill by hand from the look of the picture, if any, or as it was. */
  protected showForm(): void {
    const byHand = !this.written();
    const kept = this.pictureLook();
    if (byHand) {
      this.aiCard.setOrigin(null);
      if (kept !== null) {
        this.layLook(kept);
      }
    }
    this.assistState.set('idle');
    this.opening.set(false);
    this.tab.set('identity');
    this.focusAfterRender(() =>
      byHand ? this.creatorForm.identity.firstName().focusBoundControl() : this.portraitPanel()?.focusTitle(),
    );
  }

  /** Goes back to the opening question. The form stays until another card takes its place. */
  protected startOver(): void {
    this.opening.set(true);
    this.focusAfterRender(() => this.question()?.focusField());
  }

  /** Goes to the opening question with the card of another application that the import was given. */
  private async startFromOffered(): Promise<void> {
    const file = this.store.takeOfferedAiCard();
    if (file === null) {
      return;
    }
    this.cancelAssist();
    this.startOver();
    if (await this.aiCard.read(file)) {
      this.question()?.focusCard();
    }
  }

  private focusAfterRender(focus: () => void): void {
    afterNextRender(focus, { injector: this.injector });
  }

  /** The style chosen in the opening question, which is the one of the form. */
  protected setStyle(renderStyle: RenderStyle): void {
    this.model.update((m) => ({ ...m, visual: { ...m.visual, renderStyle } }));
  }

  /** Fills the look of the card on show with what was read in a picture. The rest of the form stays. */
  protected applyLook(reading: LookReading): void {
    const present = this.present();
    if (this.layLook(reading)) {
      this.previous.set(present);
    }
  }

  /** Lays `reading` over the form, or the draft in it, and says what it did. Returns whether the form changed. */
  private layLook(reading: LookReading, over: 'form' | 'draft' = 'form'): boolean {
    const applied = withLook(this.model(), reading, over);
    this.model.set(applied.form);
    this.lookOutcome.set(appliedText(applied, reading, this.translator));
    return applied.filled.length > 0;
  }

  /** The form as it is now, for **Torna alla scheda di prima**. */
  private present(): PreviousForm {
    return {
      model: this.model(),
      draftJobId: this.draftJobId(),
      proposed: this.proposed(),
      tagsMissing: this.tagsMissing(),
      portrait: this.portraits.state().chosen,
      ownImage: this.portraits.own()?.file ?? null,
      replaced: null,
      followGender: this.followGender,
      followRegister: this.followRegister,
    };
  }

  /** Asks for a portrait of the card in the form. */
  protected async drawPortrait(): Promise<void> {
    const model = this.model();
    this.takeTags(await this.portraits.draw(toCard(model), portraitLook(model), this.draftJobId()));
  }

  /**
   * The job of a portrait also holds the tags it wrote for the look. The form names it from then on, unless another card
   * took the place of the one it was drawn for.
   */
  private takeTags(portrait: RunningPortrait | null): void {
    if (portrait !== null && portrait.from === this.draftJobId()) {
      this.draftJobId.set(portrait.jobId);
    }
  }

  /** Asks for the change that the user describes to the card on show; the screen then follows its job until it ends. */
  protected async requestChange(): Promise<void> {
    const description = this.assistText().trim();
    if (description === '' || this.assistState() === 'waiting') {
      return;
    }
    this.assistTask.set('change');
    const base = this.changeBase();
    await this.ask(
      () => this.store.startDraft(description, base),
      (result, jobId) => this.showDraft(result, jobId),
    );
  }

  /** The card a change starts from: the stored character while the form shows it unchanged, otherwise the form. */
  private changeBase(): DraftBase {
    const id = this.id();
    return id !== undefined && !this.dirty()
      ? { character_id: id }
      : { card: toCard(this.model()), draft_job_id: this.draftJobId() };
  }

  /** Asks for the English tags alone of the look in the form, after a card that came without them. */
  protected async requestTags(): Promise<void> {
    if (this.assistState() === 'waiting') {
      return;
    }
    const look = JSON.stringify(this.model().visual);
    this.assistTask.set('tags');
    await this.ask(
      () => this.store.startTags(toCard(this.model()), this.draftJobId()),
      (result, jobId) => this.showTags(result, jobId, look),
    );
  }

  /** Queues a job of the text model with `start` and follows it; `show` gets its result, and a refusal stays on show. */
  private async ask(start: () => Promise<QueuedJob>, show: ShowResult): Promise<void> {
    this.stopAssist();
    const ticket = this.latestAssist;
    this.assistState.set('waiting');
    this.assistJob.set(null);
    this.assistError.set('');
    try {
      const job = await start();
      if (ticket !== this.latestAssist) {
        // The user cancelled, or left the card, while the request was on its way: nobody would read the result.
        this.store.cancelJob(job.id);
        return;
      }
      this.assistJob.set(job);
      if (this.assistTask() === 'draft') {
        this.cardJobId.set(job.id);
      }
      this.followDraft(job.id, show, ticket);
    } catch (failure) {
      this.refuseDraft(failure, ticket);
    }
  }

  private followDraft(jobId: string, show: ShowResult, ticket: number): void {
    this.pollTimer = setTimeout(() => void this.readDraft(jobId, show, ticket), DRAFT_POLL_MS);
  }

  private async readDraft(jobId: string, show: ShowResult, ticket: number): Promise<void> {
    try {
      const job = await this.store.draftJob(jobId);
      if (ticket !== this.latestAssist) {
        return;
      }
      this.lostReads = 0;
      if (job.status === 'completed' && job.result !== null) {
        show(job.result, jobId);
      } else if (job.status === 'failed' || job.status === 'cancelled') {
        this.failDraft(job.error_detail ?? this.translator.t('creator.assist.failed'));
      } else {
        this.assistJob.set(job);
        this.followDraft(jobId, show, ticket);
      }
    } catch (failure) {
      this.lostReads += 1;
      if (toApiError(failure).code === 'NETWORK' && this.lostReads < MAX_LOST_READS) {
        // A phone that was locked, or a backend that restarts: the job goes on without this page.
        this.followDraft(jobId, show, ticket);
      } else {
        this.refuseDraft(failure, ticket);
      }
    }
  }

  /** Shows why the request `ticket` failed, unless the screen has left it. */
  private refuseDraft(failure: unknown, ticket: number): void {
    if (ticket === this.latestAssist) {
      const error = toApiError(failure);
      if (error.status === 404 && this.cardJobId() !== null) {
        // The page was left for so long that the server has forgotten the job: the description is still here.
        this.cardJobId.set(null);
        this.assistState.set('idle');
        return;
      }
      this.failDraft(error.detail ?? this.translator.t(error.textKey));
    }
  }

  private stopAssist(): void {
    this.latestAssist += 1;
    this.lostReads = 0;
    clearTimeout(this.pollTimer);
  }

  /**
   * Fills the form with a card without taking it as the saved state, so it stays unsaved until the user saves. The form
   * it replaces is kept for `restorePrevious`. A change that changed nothing leaves the form as it is. The style of the
   * pictures is not the model's to change, so the one in the form stays, saved or not. A card written from a description
   * or from the card of another application, is another character: its look is the one of the picture, if one was read
   * for it, its own portrait is drawn, or is the picture of that card, and the earlier ones stay only to go back to.
   */
  private showDraft(result: DraftResult, jobId: string): void {
    this.assistState.set('ready');
    this.notice.set(null);
    if (this.assistTask() === 'change' && result.proposed_fields.length === 0) {
      this.proposed.set([]);
      return;
    }
    const replaced = this.assistTask() === 'draft' ? { origin: this.aiCard.origin() } : null;
    this.previous.set(this.canChange() ? { ...this.present(), replaced } : null);
    this.lookOutcome.set('');
    this.draftJobId.set(jobId);
    const drafted = toModel(result.card);
    this.model.update((m) => ({ ...drafted, visual: { ...drafted.visual, renderStyle: m.visual.renderStyle } }));
    this.followGender = false;
    this.followRegister = false;
    this.proposed.set(result.proposed_fields);
    this.tagsMissing.set(result.tags_error !== null);
    if (this.assistTask() === 'draft') {
      this.cardJobId.set(null);
      const kept = this.pictureLook();
      if (kept !== null) {
        const written = this.model();
        this.layLook(kept, 'draft');
        this.proposed.update((paths) => stillProposed(paths, written, this.model()));
      }
      this.opening.set(false);
      this.tab.set('identity');
      // A portrait that is still being drawn would take the place of the picture when it ends.
      this.portraits.cancel();
      this.portraits.choose(null);
      const picture = this.aiCard.takeDraft(result);
      if (picture === null) {
        void this.drawPortrait();
      } else {
        this.portraits.takeFile(picture);
      }
      this.focusAfterRender(() => this.portraitPanel()?.focusTitle());
    }
  }

  /**
   * Puts back the form that the last card or picture changed, with its portrait: the one that was chosen, or the one of
   * its look that was still being drawn then, whose job holds the tags of that look. What was written after it is lost,
   * and a portrait of it that is still being drawn stops.
   */
  protected restorePrevious(): void {
    const previous = this.previous();
    if (previous === null) {
      return;
    }
    this.model.set(previous.model);
    const look = portraitLook(previous.model);
    const { drawn, running } = this.portraits.state();
    const ofLook = drawn.filter((portrait) => portrait.look === look).at(-1)?.jobId;
    if (previous.portrait === OWN_IMAGE && previous.ownImage !== null) {
      this.portraits.takeFile(previous.ownImage);
    } else {
      this.portraits.choose(previous.portrait ?? ofLook ?? null);
    }
    if (previous.replaced !== null) {
      this.aiCard.setOrigin(previous.replaced.origin);
    }
    this.draftJobId.set(previous.portrait === null && ofLook !== undefined ? ofLook : previous.draftJobId);
    if (running?.look !== look) {
      this.portraits.cancel();
    }
    this.proposed.set(previous.proposed);
    this.tagsMissing.set(previous.tagsMissing);
    this.followGender = previous.followGender;
    this.followRegister = previous.followRegister;
    this.previous.set(null);
    this.lookOutcome.set('');
    this.assistState.set('idle');
  }

  /**
   * Adds the tags of `result` to the look they were asked for, `look`, and leaves the rest of the form as it is. Tags
   * for a look that the user changed meanwhile would describe another one, so they are dropped and the user asks again.
   */
  private showTags(result: DraftResult, jobId: string, look: string): void {
    if (JSON.stringify(this.model().visual) !== look) {
      this.failDraft(this.translator.t('creator.assist.lookChanged'));
      return;
    }
    const { visual } = toModel(result.card);
    this.draftJobId.set(jobId);
    this.model.update((m) => ({ ...m, visual }));
    this.proposed.update((fields) => [...new Set([...fields, ...result.proposed_fields])]);
    this.tagsMissing.set(result.tags_error !== null);
    this.assistState.set('ready');
  }

  private failDraft(reason: string): void {
    this.cardJobId.set(null);
    this.assistError.set(reason);
    this.assistState.set('failed');
  }

  /** The mark of the card field at `path`: **proposto** when the model filled it in last, otherwise none. */
  protected mark(path: string): FieldMark | null {
    return this.proposed().includes(path) ? 'proposed' : null;
  }

  /** Opens **Aspetto** at the avatar tools, where a new avatar can be drawn. */
  protected showAvatar(): void {
    this.tab.set('appearance');
    afterNextRender(() => this.avatarTools()?.focusTitle(), { injector: this.injector });
  }

  /**
   * Follows the translation that a save queued for the look of character `id`, if there is one, until it ends, and
   * shows how it ended. A read that fails ends the watch without a word: the save stands, and the store keeps the job
   * for the next screen that opens the character.
   */
  private async followTags(id: string): Promise<void> {
    this.stopTags();
    const jobId = this.store.tagsJob(id);
    if (jobId === undefined) {
      return;
    }
    const ticket = this.latestTags;
    this.tagsState.set('waiting');
    try {
      let status: QueuedJob['status'];
      do {
        await new Promise<void>((resolve) => {
          this.tagsTimer = setTimeout(resolve, DRAFT_POLL_MS);
        });
        ({ status } = await this.store.job(jobId));
        if (ticket !== this.latestTags) {
          return;
        }
      } while (status === 'queued' || status === 'running');
      const stored = status === 'completed' ? await this.store.load(id) : null;
      if (ticket !== this.latestTags) {
        return;
      }
      this.store.forgetTagsJob(id, jobId);
      this.showStoredTags(stored);
    } catch {
      if (ticket === this.latestTags) {
        this.tagsState.set(null);
      }
    }
  }

  /** Shows how a translation ended: `stored` is the character after it, null when the model could not write the tags. */
  private showStoredTags(stored: StoredCharacter | null): void {
    if (stored === null) {
      this.tagsState.set('failed');
      return;
    }
    if (stored.current_version_no === this.versionNo()) {
      this.tagsState.set(null);
      return;
    }
    this.tagsVersionNo.set(stored.current_version_no);
    if (this.dirty()) {
      this.tagsState.set('stored');
      return;
    }
    this.versionNo.set(stored.current_version_no);
    this.adopt(toModel(stored.card));
    this.tagsState.set('shown');
  }

  private stopTags(): void {
    this.latestTags += 1;
    clearTimeout(this.tagsTimer);
    this.tagsState.set(null);
  }

  /** Drops the restored draft with its portraits and starts again from the opening question. */
  protected discardDraft(): void {
    clearDraft();
    this.cancelAssist();
    this.assistState.set('idle');
    this.proposed.set([]);
    this.portraits.discardAll();
    this.description.set('');
    this.pictureLook.set(null);
    this.aiCard.clear();
    this.followGender = true;
    this.followRegister = true;
    this.adopt(emptyModel(this.translator.language()));
    this.notice.set(null);
    this.startOver();
  }

  protected async save(event: Event): Promise<void> {
    event.preventDefault();
    if (this.busy()) {
      return;
    }
    this.attempted.set(true);
    this.saveError.set(null);
    this.creatorForm().markAsTouched();
    const problem = this.creatorForm().errorSummary()[0];
    if (problem !== undefined) {
      const first = this.invalidTabs()[0];
      if (first !== undefined) {
        this.tab.set(first);
      }
      setTimeout(() => problem.fieldTree().focusBoundControl(), 0);
      return;
    }
    this.busy.set(true);
    try {
      const body = toCard(this.model());
      const id = this.id();
      if (id === undefined) {
        const created = await this.store.create(body, this.draftJobId(), this.portraits.chosenJob());
        this.baseline.set(this.model());
        this.description.set('');
        this.pictureLook.set(null);
        const origin = this.aiCard.origin();
        // Before anything else is sent: a page that is left now must not bring back a character that is saved.
        this.aiCard.clear();
        clearDraft();
        await this.portraits.handOver(created);
        if (origin !== null) {
          void this.aiCardExtras.keep(created, origin);
        }
        await this.router.navigate(['/characters', created.id, 'edit']);
      } else {
        const stored = await this.store.update(id, body, this.versionNo(), this.draftJobId());
        this.notice.set(stored.current_version_no === this.versionNo() ? 'unchanged' : 'saved');
        this.versionNo.set(stored.current_version_no);
        this.fullName.set(stored.full_name);
        this.withoutPicture.set(false);
        this.restyled.set(stored.card.visual.render_style !== this.baseline().visual.renderStyle);
        this.adopt(toModel(stored.card));
        void this.followTags(id);
      }
    } catch (failure) {
      this.saveError.set(toApiError(failure));
    } finally {
      this.busy.set(false);
    }
  }

  /** Replaces the model with `model` and takes it as the saved state. */
  private adopt(model: CreatorModel): void {
    this.draftJobId.set(null);
    this.model.set(model);
    this.baseline.set(model);
    this.creatorForm().reset();
    this.attempted.set(false);
    this.tagsMissing.set(false);
    this.previous.set(null);
    this.lookOutcome.set('');
  }
}
