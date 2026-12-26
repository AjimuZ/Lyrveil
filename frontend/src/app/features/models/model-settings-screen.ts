// Screen 9 of docs/frontend.md: **Modelli AI**, the model profiles with their local state, the choice of the text
// profile and of the image profile of each style, their download, **Applica ora**, the image quality, and the
// registration of a custom file.
import {
  ChangeDetectionStrategy,
  Component,
  Injector,
  OnDestroy,
  OnInit,
  afterNextRender,
  computed,
  effect,
  inject,
  signal,
  untracked,
  viewChild,
} from '@angular/core';

import { RouterLink } from '@angular/router';

import { sizeText } from '../../core/i18n/size-text';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { RUNTIME_DOTS, RUNTIME_WORDS, runtimeStatus } from '../../core/shell/runtime-status';
import { ObIcon } from '../../shared/ui/icon';
import { IconName } from '../../shared/ui/icon-names';
import { RENDER_STYLES } from '../characters/style-choice';
import { RenderStyle } from '../chats/chats.model';
import { ResourcesStore } from '../resources/resources-store';
import { DownloadDialog } from './download-dialog';
import { ModelDownloadCard } from './model-download-card';
import { itemText } from './model-download-text';
import { ModelDownloadsStore } from './model-downloads-store';
import { DownloadableProfile, percentOf } from './model-downloads.model';
import { modelNote } from './model-note';
import { FollowedJob, ModelSettingsStore } from './model-settings-store';
import {
  CUSTOM_TEMPLATES,
  CustomTemplate,
  FileState,
  IMAGE_QUALITIES,
  ImageQuality,
  LocalFile,
  ModelKind,
  ModelProfile,
  ProfileSlot,
  Tier,
} from './model-settings.model';

const STATE_TEXT = {
  verified: 'models.state.verified',
  size_mismatch: 'models.state.sizeMismatch',
  missing: 'models.state.missing',
} as const satisfies Record<FileState, TextKey>;

const TIER_TEXT = {
  target: 'models.tier.target',
  reduced: 'models.tier.reduced',
} as const satisfies Record<Tier, TextKey>;

const TEMPLATE_TEXT = {
  gemma4: 'models.template.gemma4',
  mistral_v3_tekken: 'models.template.mistral',
  chatml: 'models.template.chatml',
} as const satisfies Record<CustomTemplate, TextKey>;

const QUALITY_TEXT = {
  alta: { label: 'models.imageQuality.alta', hint: 'models.imageQuality.altaHint' },
  rapida: { label: 'models.imageQuality.rapida', hint: 'models.imageQuality.rapidaHint' },
} as const satisfies Record<ImageQuality, { readonly label: TextKey; readonly hint: TextKey }>;

const TASK_TEXT = {
  transcription: 'models.speech.transcription',
  speech: 'models.speech.speech',
} as const satisfies Record<NonNullable<DownloadableProfile['task']>, TextKey>;

/** One of the three lists on screen: the profiles that fit `slot`, and the one in use there. */
interface Section {
  readonly slot: ProfileSlot;
  readonly kind: ModelKind;
  readonly title: TextKey;
  readonly profiles: readonly ModelProfile[];
  readonly activeId: string;
}

/** The lists of optional models under the three lists. Their models work on the processor, and none has to be chosen. */
const OPTIONAL_LISTS = [
  { kind: 'speech', title: 'models.speech.title', hint: 'models.speech.hint' },
  { kind: 'vision', title: 'models.vision.title', hint: 'models.vision.hint' },
] as const satisfies readonly { kind: DownloadableProfile['kind']; title: TextKey; hint: TextKey }[];

/** What the row of a model shows while the open download holds the model. */
interface DownloadPart {
  readonly text: TextKey;
  readonly percent: number;
  readonly icon: IconName;
  readonly ready: boolean;
  /** Nothing went wrong with it: the row does not warn. */
  readonly moving: boolean;
}

const GIGABYTE = 1024 ** 3;

/**
 * The model settings, titled **Modelli AI**. **Modello di testo**, **Modello per immagini anime** and **Modello per
 * immagini realistiche** (ADR 0104) each open with a card of the profile in use: its name, the runtime's state in words
 * from the shared resources store (**Pronto**, **Si avvia…**, **In pausa**), its size and, for text, the context the
 * launch file gives it. While its file is not in place the card says **Scelto** and the state of the file, since nothing
 * can use it. Below it the list holds every profile of the catalog and every registered custom file with its size,
 * licence, tier and local state, and what else to know of a second image model (model-note.ts). A missing or
 * wrong-size file has **Scarica** in the place of **Usa**: it opens the license dialog, and once accepted the download
 * shows in a card above the lists and as the state of its rows (ADR 0107). One download is open at a time, so the other
 * **Scarica** wait and say why. A profile above the machine's tier is listed but cannot be chosen or downloaded.
 * **Usa** (named **Usa questo modello**, described by the profile's name) makes a profile the active one of its list
 * through `PATCH /settings/models`. For text that writes the launch file and shows **Applica ora**, which reloads the
 * model once the running reply ends; the job is followed until it ends. An image profile and **Qualità immagini**
 * (**Alta** or **Rapida**, for both styles) hold from the next image, so they have nothing to apply (ADR 0088). The
 * video memory one model uses is not shown: no API gives it. **Aggiungi file locale** registers a file already in a
 * model folder as a custom profile, marked **non verificato**; a checkpoint asks which style it draws. **Modelli per i
 * vocali** lists the two optional speech models of the catalog with what each one is for (ADR 0092), and **Lettura delle
 * immagini** the optional model that reads a character's look in a picture (ADR 0116): there is one for each task, so
 * nothing is chosen, only downloaded.
 */
@Component({
  selector: 'lyr-model-settings-screen',
  imports: [RouterLink, TranslatePipe, ObIcon, ModelDownloadCard, DownloadDialog],
  templateUrl: './model-settings-screen.html',
  styleUrl: './model-settings-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ModelSettingsScreen implements OnInit, OnDestroy {
  protected readonly store = inject(ModelSettingsStore);
  protected readonly downloads = inject(ModelDownloadsStore);
  private readonly resources = inject(ResourcesStore);
  private readonly translator = inject(Translator);
  private readonly injector = inject(Injector);
  private readonly dialog = viewChild(DownloadDialog);
  private readonly card = viewChild(ModelDownloadCard);
  private readonly sizes = new Intl.NumberFormat(this.translator.locale(), { maximumFractionDigits: 1 });
  private readonly counts = new Intl.NumberFormat(this.translator.locale());

  protected readonly templates = CUSTOM_TEMPLATES.map((value) => ({ value, label: TEMPLATE_TEXT[value] }));
  protected readonly styles = RENDER_STYLES;
  protected readonly qualities = IMAGE_QUALITIES;
  protected readonly qualityText = QUALITY_TEXT;
  /** A reload or a registration is under way. Its job is followed to the end and can wait in the queue for minutes. */
  protected readonly busy = signal(false);
  /** A chosen profile or quality is on its way to the server. The quality waits for that only: no job depends on it. */
  protected readonly saving = signal(false);
  /** The id of the custom profile whose removal waits for a confirmation, or null. */
  protected readonly confirmingRemove = signal<string | null>(null);

  protected readonly newKind = signal<ModelKind>('text');
  protected readonly newFile = signal('');
  /** Starts on the family of the default profile, rocinante-x-12b (ADR 0045); `gemma4` stays offered. */
  protected readonly newTemplate = signal<CustomTemplate>('mistral_v3_tekken');
  protected readonly newStyle = signal<RenderStyle>('anime');

  protected readonly sections = computed<readonly Section[]>(() => {
    const settings = this.store.settings();
    if (settings === null) {
      return [];
    }
    const drawing = (style: RenderStyle): readonly ModelProfile[] => settings.image.filter((item) => item.style === style);
    return [
      {
        slot: 'text',
        kind: 'text',
        title: 'models.text.title',
        profiles: settings.text,
        activeId: settings.active.text,
      },
      {
        slot: 'anime',
        kind: 'image',
        title: 'models.anime.title',
        profiles: drawing('anime'),
        activeId: settings.active.image,
      },
      {
        slot: 'realistic',
        kind: 'image',
        title: 'models.realistic.title',
        profiles: drawing('realistic'),
        activeId: settings.active.realistic_image,
      },
    ];
  });

  /** The optional models of the catalog. Only the download overview tells them, so there is no list until its answer. */
  protected readonly optionalLists = computed(() => {
    const known = this.downloads.profiles() ?? [];
    const lists = OPTIONAL_LISTS.map((list) => ({ ...list, models: known.filter((one) => one.kind === list.kind) }));
    return lists.filter((list) => list.models.length > 0);
  });

  /** The unregistered files of the folder of the chosen kind. */
  protected readonly candidates = computed<readonly LocalFile[]>(() =>
    (this.store.settings()?.local_files ?? []).filter((item) => item.kind === this.newKind()),
  );

  /** The file the form will register: the chosen one while it is still listed, otherwise the first. */
  protected readonly chosenFile = computed(() => {
    const files = this.candidates();
    return files.find((item) => item.file === this.newFile())?.file ?? files[0]?.file ?? '';
  });

  /** What the text and image runtimes are doing now, from the last GPU state the resources store holds. */
  private readonly runtimes = computed(() => runtimeStatus(this.resources.gpuState()));

  /** Whether **Scarica** waits: a download is open, or a command about one is on its way. */
  protected readonly downloadLocked = computed(() => this.downloads.open() !== null || this.downloads.busy());
  /** The file states of the last download overview that the settings were read again for. */
  private comparedStates = '';

  constructor() {
    // External sync: a download changes the files on the server, and the settings say which model can be chosen. When the
    // two reads disagree the settings are read again, once for each set of states, so a lasting difference cannot loop.
    effect(() => {
      const known = this.downloads.profiles() ?? [];
      const settings = this.store.settings();
      if (settings === null) {
        return;
      }
      const shown = new Map([...settings.text, ...settings.image].map((profile) => [profile.id, profile.state]));
      const differ = known.some((profile) => shown.has(profile.id) && shown.get(profile.id) !== profile.state);
      const states = known.map((profile) => `${profile.id}:${profile.state}`).join(' ');
      if (differ && states !== this.comparedStates) {
        this.comparedStates = states;
        untracked(() => void this.store.load());
      }
    });
  }

  ngOnInit(): void {
    this.store.clearActionError();
    void this.store.load();
    this.resources.acquire();
    this.downloads.acquire();
  }

  ngOnDestroy(): void {
    this.store.stopFollowing();
    this.resources.release();
    this.downloads.release();
  }

  /** The profile of the section that is in use, or undefined when the list does not hold it. */
  protected activeOf(section: Section): ModelProfile | undefined {
    return section.profiles.find((profile) => profile.id === section.activeId);
  }

  /** What the profile of a slot is called: **In uso**, or **Scelto** while its file is not in place. */
  protected activeText(profile: ModelProfile): TextKey {
    return profile.state === 'verified' ? 'models.active' : 'models.chosen';
  }

  protected runtimeWord(kind: ModelKind): TextKey {
    return RUNTIME_WORDS[this.runtimes()[kind]];
  }

  /** The `.ob-status-dot` modifier next to the word; the dot repeats the word and never stands alone. */
  protected runtimeDot(kind: ModelKind): string | null {
    return RUNTIME_DOTS[this.runtimes()[kind]];
  }

  /**
   * The context size of `profile` in tokens, when the resources read names that profile as the loaded one and gives a
   * size; otherwise null, and the card leaves the fact out.
   */
  protected contextSize(profile: ModelProfile): string | null {
    const model = this.resources.snapshot()?.model;
    if (model === null || model === undefined || model.profile_id !== profile.id || model.context_size === null) {
      return null;
    }
    return this.counts.format(model.context_size);
  }

  protected stateText(profile: { readonly state: FileState }): TextKey {
    return STATE_TEXT[profile.state];
  }

  protected tierText(tier: Tier): TextKey {
    return TIER_TEXT[tier];
  }

  /** What to know of the profile before choosing it, or null. */
  protected readonly noteOf = modelNote;

  protected templateText(profile: ModelProfile): TextKey | null {
    const known = CUSTOM_TEMPLATES.find((value) => value === profile.template);
    return known === undefined ? null : TEMPLATE_TEXT[known];
  }

  /** Returns the size in gigabytes (1024³ bytes) with one decimal, in the interface locale. */
  protected size(bytes: number): string {
    return this.sizes.format(bytes / GIGABYTE);
  }

  /** The size of an optional model, which is far below a gigabyte, in megabytes. */
  protected optionalSize(model: DownloadableProfile): string {
    return sizeText(model.bytes, this.translator.locale());
  }

  /** What the speech model is for, or null for the vision model and for a task this version does not know. */
  protected taskText(model: DownloadableProfile): TextKey | null {
    return model.task === null ? null : (TASK_TEXT[model.task] ?? null);
  }

  /** Whether the machine's tier is below the profile's: it is listed but cannot be chosen. */
  protected aboveTier(profile: ModelProfile): boolean {
    return this.store.settings()?.tier === 'reduced' && profile.min_tier === 'target';
  }

  /** The state of the profile in the open download, or null when the download does not hold it. */
  protected downloadOf(profile: { readonly id: string }): DownloadPart | null {
    const download = this.downloads.open();
    const item = download?.profiles.find((one) => one.id === profile.id);
    if (!download || item === undefined) {
      return null;
    }
    const ready = item.state === 'ready';
    const text = itemText(download, item);
    const moving = text !== 'models.state.failed' && text !== 'models.state.interrupted';
    return { text, percent: percentOf(item), icon: ready ? 'circle-check' : moving ? 'download' : 'circle-alert', ready, moving };
  }

  /** Whether the row offers **Scarica**: a catalog model that this computer can run and whose files are not there. */
  protected canDownload(profile: ModelProfile): boolean {
    return (
      !profile.custom && profile.state !== 'verified' && !this.aboveTier(profile) && this.downloadOf(profile) === null
    );
  }

  /** Whether the row of an optional model offers **Scarica**. */
  protected canDownloadOptional(model: DownloadableProfile): boolean {
    return model.state !== 'verified' && this.downloadOf(model) === null;
  }

  /** Opens the license dialog. The button is never natively disabled, so the keyboard can reach its reason. */
  protected download(profile: { readonly id: string }): void {
    if (!this.downloadLocked()) {
      this.dialog()?.open([profile.id]);
    }
  }

  /** The button that opened the dialog is gone with the start, so the focus goes to the card of the download. */
  protected downloadStarted(): void {
    afterNextRender(() => this.card()?.focus(), { injector: this.injector });
  }

  protected async choose(slot: ProfileSlot, profile: ModelProfile): Promise<void> {
    this.saving.set(true);
    try {
      if (await this.store.select(slot, profile.id)) {
        // Another model is needed now, so what the chat list and the chats offer to download can change.
        void this.downloads.refresh();
      }
    } finally {
      this.saving.set(false);
    }
  }

  /** Sends the chosen quality. The chips are never natively disabled, because a disabled element loses the keyboard
   * focus; a click while another choice is being saved does nothing. */
  protected async chooseQuality(quality: ImageQuality): Promise<void> {
    if (this.saving() || quality === this.store.settings()?.image_quality) {
      return;
    }
    this.saving.set(true);
    try {
      await this.store.setQuality(quality);
    } finally {
      this.saving.set(false);
    }
  }

  protected async apply(): Promise<void> {
    this.busy.set(true);
    try {
      await this.store.applyNow();
    } finally {
      this.busy.set(false);
    }
  }

  protected async remove(profile: ModelProfile): Promise<void> {
    this.confirmingRemove.set(null);
    await this.store.unregister(profile.id);
  }

  protected async register(event: Event): Promise<void> {
    event.preventDefault();
    const file = this.chosenFile();
    if (file === '' || this.busy()) {
      return;
    }
    this.busy.set(true);
    try {
      await this.store.register(
        this.newKind() === 'text'
          ? { kind: 'text', file, template: this.newTemplate() }
          : { kind: 'image', file, style: this.newStyle() },
      );
    } finally {
      this.busy.set(false);
    }
  }

  protected pickKind(event: Event): void {
    this.newKind.set(this.valueOf(event) === 'image' ? 'image' : 'text');
    this.newFile.set('');
  }

  protected pickTemplate(event: Event): void {
    const known = CUSTOM_TEMPLATES.find((value) => value === this.valueOf(event));
    if (known !== undefined) {
      this.newTemplate.set(known);
    }
  }

  protected pickStyle(event: Event): void {
    this.newStyle.set(this.valueOf(event) === 'realistic' ? 'realistic' : 'anime');
  }

  protected valueOf(event: Event): string {
    return (event.target as HTMLInputElement | HTMLSelectElement).value;
  }

  /** The line that tells where a followed job stands. */
  protected jobText(job: FollowedJob): string {
    const queued: Record<FollowedJob['purpose'], TextKey> = {
      reload: 'models.reload.queued',
      register: 'models.register.queued',
    };
    const running: Record<FollowedJob['purpose'], TextKey> = {
      reload: 'models.reload.running',
      register: 'models.register.running',
    };
    const done: Record<FollowedJob['purpose'], TextKey> = {
      reload: 'models.reload.done',
      register: 'models.register.done',
    };
    const failed: Record<FollowedJob['purpose'], TextKey> = {
      reload: 'models.reload.failed',
      register: 'models.register.failed',
    };
    switch (job.status) {
      case 'queued':
        return this.translator.t(queued[job.purpose]);
      case 'running':
        return this.translator.t(running[job.purpose]);
      case 'completed':
        return this.translator.t(done[job.purpose]);
      default:
        return job.errorDetail ?? this.translator.t(failed[job.purpose]);
    }
  }

  protected jobFailed(job: FollowedJob): boolean {
    return job.status === 'failed' || job.status === 'cancelled';
  }
}
