// Screen 9 of docs/frontend.md: **Modelli AI**, the model profiles with their local state, the choice of the text
// profile and of the image profile of each style, **Applica ora**, the image quality, and the registration of a custom
// file.
import { ChangeDetectionStrategy, Component, OnDestroy, OnInit, computed, inject, signal } from '@angular/core';

import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { RUNTIME_DOTS, RUNTIME_WORDS, runtimeStatus } from '../../core/shell/runtime-status';
import { ObIcon } from '../../shared/ui/icon';
import { RENDER_STYLES } from '../characters/style-choice';
import { RenderStyle } from '../chats/chats.model';
import { ResourcesStore } from '../resources/resources-store';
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

/** One of the three lists on screen: the profiles that fit `slot`, and the one in use there. */
interface Section {
  readonly slot: ProfileSlot;
  readonly kind: ModelKind;
  readonly title: TextKey;
  readonly profiles: readonly ModelProfile[];
  readonly activeId: string;
}

const GIGABYTE = 1024 ** 3;

/**
 * The model settings, titled **Modelli AI**. **Modello di testo**, **Modello per immagini anime** and **Modello per
 * immagini realistiche** (ADR 0104) each open with a card of the profile in use: its name, the runtime's state in words
 * from the shared resources store (**Pronto**, **Si avvia…**, **In pausa**), its size and, for text, the context the
 * launch file gives it. While its file is not in place the card says **Scelto** and the state of the file, since nothing
 * can use it. Below it the list holds every profile of the catalog and every registered custom file with its size,
 * licence, tier and local state; a missing or wrong-size file shows its exact download command with a copy button. A
 * profile above the machine's tier is listed but cannot be chosen. **Usa** (named **Usa questo modello**, described by
 * the profile's name) makes a profile the active one of its list through `PATCH /settings/models`. For text that writes
 * the launch file and shows **Applica ora**, which reloads the model once the running reply ends; the job is followed
 * until it ends. An image profile and **Qualità immagini** (**Alta** or **Rapida**, for both styles) hold from the next
 * image, so they have nothing to apply (ADR 0088). The video memory one model uses is not shown: no API gives it.
 * **Aggiungi file locale** registers a file already in a model folder as a custom profile, marked **non verificato**; a
 * checkpoint asks which style it draws.
 */
@Component({
  selector: 'lyr-model-settings-screen',
  imports: [RouterLink, TranslatePipe, ObIcon],
  templateUrl: './model-settings-screen.html',
  styleUrl: './model-settings-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ModelSettingsScreen implements OnInit, OnDestroy {
  protected readonly store = inject(ModelSettingsStore);
  private readonly resources = inject(ResourcesStore);
  private readonly translator = inject(Translator);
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
  /** The id of the profile whose download command was just copied, or null. */
  protected readonly copied = signal<string | null>(null);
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

  ngOnInit(): void {
    this.store.clearActionError();
    void this.store.load();
    this.resources.acquire();
  }

  ngOnDestroy(): void {
    this.store.stopFollowing();
    this.resources.release();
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

  protected stateText(profile: ModelProfile): TextKey {
    return STATE_TEXT[profile.state];
  }

  protected tierText(tier: Tier): TextKey {
    return TIER_TEXT[tier];
  }

  protected templateText(profile: ModelProfile): TextKey | null {
    const known = CUSTOM_TEMPLATES.find((value) => value === profile.template);
    return known === undefined ? null : TEMPLATE_TEXT[known];
  }

  /** Returns the size in gigabytes (1024³ bytes) with one decimal, in the interface locale. */
  protected size(bytes: number): string {
    return this.sizes.format(bytes / GIGABYTE);
  }

  /** Whether the machine's tier is below the profile's: it is listed but cannot be chosen. */
  protected aboveTier(profile: ModelProfile): boolean {
    return this.store.settings()?.tier === 'reduced' && profile.min_tier === 'target';
  }

  protected async choose(slot: ProfileSlot, profile: ModelProfile): Promise<void> {
    this.saving.set(true);
    try {
      await this.store.select(slot, profile.id);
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

  protected async copy(profile: ModelProfile): Promise<void> {
    if (profile.download_command === null) {
      return;
    }
    try {
      await navigator.clipboard.writeText(profile.download_command);
      this.copied.set(profile.id);
    } catch {
      // The command stays on screen for a manual copy; the button simply does not confirm.
      this.copied.set(null);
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
