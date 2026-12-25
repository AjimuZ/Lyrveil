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
import { ObIcon } from '../../shared/ui/icon';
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
  SEED_OPTIONS,
  SUBJECT_FOR_GENDER,
  SUBJECT_OPTIONS,
  TRAIT_OPTIONS,
} from './creator-options';
import { clearDraft, readDraft, writeDraft } from './draft-storage';
import { FieldMark, FieldShell } from './field-shell';
import { HasUnsavedChanges } from './leave-guard';
import { StyleChoice } from './style-choice';
import { TagPicker } from './tag-picker';
import { fieldLabelKey } from './version-diff';
import { RenderStyle } from '../chats/chats.model';
import { GENDER_OPTIONS, LANGUAGE_OPTIONS } from '../chats/new-chat-dialog';

export type CreatorTab = 'identity' | 'personality' | 'communication' | 'appearance';

type Phase = 'loading' | 'ready' | 'failed';
/** The assisted draft: nothing asked, a job queued or running, a draft shown in the form, or a refusal. */
type AssistState = 'idle' | 'waiting' | 'ready' | 'failed';
/** What the last assist job writes: a card from a description, a change to the card on show, or its tags alone. */
type AssistTask = 'draft' | 'change' | 'tags';
/** The form as it was before a draft replaced it, with what goes with its fields. */
interface PreviousForm {
  readonly model: CreatorModel;
  readonly draftJobId: string | null;
  readonly proposed: readonly string[];
  readonly tagsMissing: boolean;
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

/** How often the screen reads a job it waits for: the draft, and the tags of a saved look. */
export const DRAFT_POLL_MS = 1000;
/** The longest description the server accepts (`POST /characters/drafts`). */
export const MAX_DESCRIPTION_LENGTH = 2000;

/**
 * Creates a character (`/characters/new`) or edits one (`/characters/:id/edit`). The form model is a signal that
 * Signal Forms wraps; the schema of `card-form` validates it with Italian messages. Nothing is sent while a field is
 * invalid. A new character keeps a local draft in the browser until it is saved, and leaving with unsaved changes asks
 * first (`leaveWithConfirmation`). A refusal from the server stays on the screen with its explanation.
 *
 * The assist panel asks the server for a draft from a description (`POST /characters/drafts`) and reads its job every
 * DRAFT_POLL_MS until it ends. A completed draft fills the form but is not the saved state: the form stays unsaved, the
 * fields the model filled are listed, and only **Salva personaggio** stores it. With a card on show the description can
 * also be a change to it: the server keeps what the card locks, the fields that changed are listed, and one button puts
 * the previous form back, since a model can rewrite a field that nobody mentioned. The style of the pictures stays the
 * one chosen in the form: the model never writes it (ADR 0104). The draft brings the English tags of its look; when the
 * model could not write them the panel says so and offers to ask for them alone (`POST /characters/drafts/tags`).
 *
 * A create or a save whose look has no tags for its text leaves the server a translation to run when the model is free
 * (ADR 0110). The screen follows it, says how it ended, and shows the new tags unless the form holds unsaved changes:
 * those stay, and the next save keeps the new tags because it names the version the form was filled from.
 *
 * The Images tab holds the avatar tools of an existing character; a new one gets them after its first save, because
 * assets belong to a stored character. A save that changes the style suggests a new avatar, since the old one stays.
 * Not delivered here, so no control is drawn for it: the token counter of the examples and the first-chunk warning of
 * the persistent prompt.
 *
 * The header holds the import and export actions of a character file (`lyr-card-actions`, ADR 0073): an imported
 * file becomes a character at once and opens on its own edit screen.
 */
@Component({
  selector: 'lyr-character-creator',
  imports: [
    FormField,
    FieldShell,
    StyleChoice,
    TagPicker,
    TranslatePipe,
    RouterLink,
    ObIcon,
    AvatarTools,
    CardActions,
  ],
  templateUrl: './character-creator-screen.html',
  styleUrl: './character-creator-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
  providers: [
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

  protected readonly assistLimit = MAX_DESCRIPTION_LENGTH;
  protected readonly assistText = signal('');
  protected readonly assistState = signal<AssistState>('idle');
  /** The draft job as last read, for its queue position and status while the screen waits. */
  protected readonly assistJob = signal<QueuedJob | null>(null);
  /** The Italian reason a draft was refused or failed. */
  protected readonly assistError = signal('');
  /** The card fields the last draft filled in, as dotted paths. */
  protected readonly proposed = signal<readonly string[]>([]);
  /** The labels of the proposed fields, once each, in card order; a path without a label is left out. */
  protected readonly proposedLabels = computed(() => {
    const keys = this.proposed()
      .map((path) => fieldLabelKey(path))
      .filter((key) => key !== null);
    return [...new Set(keys)].map((key) => this.translator.t(key)).join(', ');
  });
  /** True while the assisted card in the form has no English tags because the model could not write them. */
  protected readonly tagsMissing = signal(false);
  protected readonly assistTask = signal<AssistTask>('draft');
  /** Whether the form holds a card that a description can change. */
  protected readonly canChange = computed(() => this.id() !== undefined || this.dirty());
  /** What **Torna alla scheda di prima** puts back; null when no draft replaced a written form since the last save. */
  protected readonly previous = signal<PreviousForm | null>(null);
  /**
   * The job whose tags the form holds, so that the server knows which text each of them was written for: a text the user
   * rewrites afterwards gets new ones. Null for a form that no draft filled. Set it before the model that comes with it.
   */
  private draftJobId: string | null = null;
  private pollTimer: ReturnType<typeof setTimeout> | undefined;
  /** Raised whenever the screen asks for another draft or leaves the card it was for, so that an older one stops. */
  private latestAssist = 0;
  protected readonly tagsState = signal<TagsState | null>(null);
  /** The version that a translation stored its tags as. */
  protected readonly tagsVersionNo = signal(0);
  private tagsTimer: ReturnType<typeof setTimeout> | undefined;
  /** Raised whenever the screen follows another translation or none, so that an older one stops. */
  private latestTags = 0;
  /** The id of the stored character the form holds; undefined for a new one. */
  private shownId: string | undefined;
  /** The style of the pictures as last loaded or saved. */
  private storedStyle: RenderStyle = 'anime';

  protected readonly vocabulary = signal(new Vocabulary([]));
  // A new character speaks the interface language until the user picks another (ADR 0065).
  protected readonly model = signal<CreatorModel>(emptyModel(this.translator.language()));
  protected readonly creatorForm = form(this.model, creatorSchema(() => this.vocabulary(), this.translator), {
    name: 'character',
  });

  private readonly baseline = signal(JSON.stringify(emptyModel(this.translator.language())));
  /** True while the form differs from what was loaded or last saved. */
  protected readonly dirty = computed(() => JSON.stringify(this.model()) !== this.baseline());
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
    // External sync: the draft in the browser follows the form while a new character is being written.
    effect(() => {
      const model = this.model();
      if (this.phase() === 'ready' && this.id() === undefined) {
        untracked(() => (this.dirty() ? writeDraft({ model, draftJobId: this.draftJobId }) : clearDraft()));
      }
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
    this.destroyRef.onDestroy(() => {
      this.stopAssist();
      this.stopTags();
    });
  }

  async ngOnInit(): Promise<void> {
    try {
      this.vocabulary.set(await this.store.vocabulary());
      const id = this.id();
      if (id === undefined) {
        const draft = readDraft();
        if (draft !== null) {
          this.draftJobId = draft.draftJobId;
          this.model.set(draft.model);
          this.notice.set('draft');
        }
      } else {
        await this.openStored(id);
      }
      this.phase.set('ready');
    } catch (failure) {
      this.loadError.set(toApiError(failure));
      this.phase.set('failed');
    }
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
    return this.dirty();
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
   * Asks for a draft of the description, from nothing or as a `change` to the card on show; the screen then follows its
   * job until it ends.
   */
  protected async requestDraft(change: boolean): Promise<void> {
    const description = this.assistText().trim();
    if (description === '' || this.assistState() === 'waiting') {
      return;
    }
    this.assistTask.set(change ? 'change' : 'draft');
    const base = change ? this.changeBase() : {};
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
      : { card: toCard(this.model()), draft_job_id: this.draftJobId };
  }

  /** Asks for the English tags alone of the look in the form, after a draft that came without them. */
  protected async requestTags(): Promise<void> {
    if (this.assistState() === 'waiting') {
      return;
    }
    const look = JSON.stringify(this.model().visual);
    this.assistTask.set('tags');
    await this.ask(
      () => this.store.startTags(toCard(this.model()), this.draftJobId),
      (result, jobId) => this.showTags(result, jobId, look),
    );
  }

  /** Queues an assist job with `start` and follows it; `show` gets its result, and a refusal stays in the panel. */
  private async ask(start: () => Promise<QueuedJob>, show: ShowResult): Promise<void> {
    this.stopAssist();
    const ticket = this.latestAssist;
    this.assistState.set('waiting');
    this.assistError.set('');
    try {
      const job = await start();
      if (ticket === this.latestAssist) {
        this.assistJob.set(job);
        this.followDraft(job.id, show, ticket);
      }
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
      if (job.status === 'completed' && job.result !== null) {
        show(job.result, jobId);
      } else if (job.status === 'failed' || job.status === 'cancelled') {
        this.failDraft(job.error_detail ?? this.translator.t('creator.assist.failed'));
      } else {
        this.assistJob.set(job);
        this.followDraft(jobId, show, ticket);
      }
    } catch (failure) {
      this.refuseDraft(failure, ticket);
    }
  }

  /** Shows why the request `ticket` failed, unless the screen has left it. */
  private refuseDraft(failure: unknown, ticket: number): void {
    if (ticket === this.latestAssist) {
      const error = toApiError(failure);
      this.failDraft(error.detail ?? this.translator.t(error.textKey));
    }
  }

  private stopAssist(): void {
    this.latestAssist += 1;
    clearTimeout(this.pollTimer);
  }

  /**
   * Fills the form with the draft without taking it as the saved state, so it stays unsaved until the user saves. The
   * form it replaces is kept for `restorePrevious`. A change that changed nothing leaves the form as it is. The style of
   * the pictures is not the draft's to change, so the one in the form stays, saved or not.
   */
  private showDraft(result: DraftResult, jobId: string): void {
    this.assistState.set('ready');
    this.notice.set(null);
    if (this.assistTask() === 'change' && result.proposed_fields.length === 0) {
      this.proposed.set([]);
      return;
    }
    this.previous.set(
      this.canChange()
        ? {
            model: this.model(),
            draftJobId: this.draftJobId,
            proposed: this.proposed(),
            tagsMissing: this.tagsMissing(),
            followGender: this.followGender,
            followRegister: this.followRegister,
          }
        : null,
    );
    this.draftJobId = jobId;
    const drafted = toModel(result.card);
    this.model.update((m) => ({ ...drafted, visual: { ...drafted.visual, renderStyle: m.visual.renderStyle } }));
    this.followGender = false;
    this.followRegister = false;
    this.proposed.set(result.proposed_fields);
    this.tagsMissing.set(result.tags_error !== null);
  }

  /** Puts back the form that the last draft replaced. What was written after that draft is lost with it. */
  protected restorePrevious(): void {
    const previous = this.previous();
    if (previous === null) {
      return;
    }
    this.draftJobId = previous.draftJobId;
    this.model.set(previous.model);
    this.proposed.set(previous.proposed);
    this.tagsMissing.set(previous.tagsMissing);
    this.followGender = previous.followGender;
    this.followRegister = previous.followRegister;
    this.previous.set(null);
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
    this.draftJobId = jobId;
    this.model.update((m) => ({ ...m, visual }));
    this.proposed.update((fields) => [...new Set([...fields, ...result.proposed_fields])]);
    this.tagsMissing.set(result.tags_error !== null);
    this.assistState.set('ready');
  }

  private failDraft(reason: string): void {
    this.assistError.set(reason);
    this.assistState.set('failed');
  }

  /** The mark of the card field at `path`: **proposto** when the last assisted draft filled it in, otherwise none. */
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

  /** Drops the restored draft and starts again from an empty form. */
  protected discardDraft(): void {
    clearDraft();
    this.followGender = true;
    this.followRegister = true;
    this.adopt(emptyModel(this.translator.language()));
    this.notice.set(null);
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
        const created = await this.store.create(body, this.draftJobId);
        this.baseline.set(JSON.stringify(this.model()));
        clearDraft();
        await this.router.navigate(['/characters', created.id, 'edit']);
      } else {
        const stored = await this.store.update(id, body, this.versionNo(), this.draftJobId);
        this.notice.set(stored.current_version_no === this.versionNo() ? 'unchanged' : 'saved');
        this.versionNo.set(stored.current_version_no);
        this.fullName.set(stored.full_name);
        this.restyled.set(stored.card.visual.render_style !== this.storedStyle);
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
    this.draftJobId = null;
    this.model.set(model);
    this.baseline.set(JSON.stringify(model));
    this.storedStyle = model.visual.renderStyle;
    this.creatorForm().reset();
    this.attempted.set(false);
    this.tagsMissing.set(false);
    this.previous.set(null);
  }
}
