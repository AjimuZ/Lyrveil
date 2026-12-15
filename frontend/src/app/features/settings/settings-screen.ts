// Screen 8 of docs/frontend.md: the settings hub. The default persona, the settings the backend has, and the links to
// the other settings screens.
import { ChangeDetectionStrategy, Component, OnDestroy, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiError, toApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey } from '../../core/i18n/translator';
import { vramInGigabytes } from '../../core/shell/runtime-status';
import { ObAvatar } from '../../shared/ui/avatar';
import { ObIcon } from '../../shared/ui/icon';
import { ObPill } from '../../shared/ui/pill';
import { GrammaticalGender } from '../chats/chats.model';
import { ModelSettingsStore } from '../models/model-settings-store';
import { Persona } from '../personas/persona.model';
import { PersonasStore } from '../personas/personas-store';
import { ResourcesStore } from '../resources/resources-store';
import { AppSettingsStore } from './app-settings-store';

const GENDER_TEXT = {
  femminile: 'settings.persona.gender.femminile',
  maschile: 'settings.persona.gender.maschile',
  non_indicato: 'settings.persona.gender.non_indicato',
} as const satisfies Record<GrammaticalGender, TextKey>;

/**
 * The hub of `/settings`, laid out as a settings list. A card shows the default persona (from `GET /personas`; there is
 * always exactly one) with the link to **Le tue persone**. **Generali** has the interface language, read-only because
 * 1.0 ships Italian only, and the **Modalità diagnostica** switch, the one key `PATCH /settings` accepts.
 * **Intelligenza artificiale** links to **Modelli AI**, with the active text and image models' names, and to
 * **Risorse AI**, with the card's memory in use; the hub holds the resources store while it is open. **Dati e backup**
 * links to its placeholder screen. The settings of docs/frontend.md that have no API yet (time zone, the characters'
 * default language, the first-start notice, the proactive, photo detection and contextual image switches) and an
 * Info section are not drawn (ADR 0057).
 */
@Component({
  selector: 'lyr-settings-screen',
  imports: [RouterLink, TranslatePipe, ObAvatar, ObIcon, ObPill],
  templateUrl: './settings-screen.html',
  styleUrl: './settings-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SettingsScreen implements OnInit, OnDestroy {
  protected readonly settings = inject(AppSettingsStore);
  private readonly personas = inject(PersonasStore);
  private readonly models = inject(ModelSettingsStore);
  private readonly resources = inject(ResourcesStore);
  private latestPersonaRead = 0;

  protected readonly persona = signal<Persona | null>(null);
  protected readonly personaLoading = signal(true);
  protected readonly personaError = signal<ApiError | null>(null);

  /** The display names of the active text and image models, joined; null until the model settings are read. */
  protected readonly modelNames = computed(() => {
    const settings = this.models.settings();
    if (settings === null) {
      return null;
    }
    const names = [
      settings.text.find((profile) => profile.id === settings.active.text)?.display_name,
      settings.image.find((profile) => profile.id === settings.active.image)?.display_name,
    ].filter((name) => name !== undefined && name !== '');
    return names.length === 0 ? null : names.join(' · ');
  });

  /** The card's memory in use and in total, in GB, or null while it is unknown. */
  protected readonly vram = computed(() => vramInGigabytes(this.resources.snapshot()?.vram));

  ngOnInit(): void {
    void this.settings.load();
    void this.models.load();
    void this.loadPersona();
    this.resources.acquire();
  }

  ngOnDestroy(): void {
    this.resources.release();
  }

  /** Reads the default persona. A read that a newer one overtook is dropped. */
  protected async loadPersona(): Promise<void> {
    const ticket = ++this.latestPersonaRead;
    this.personaLoading.set(true);
    try {
      const active = await this.personas.listActive();
      if (ticket === this.latestPersonaRead) {
        this.persona.set(active.find((persona) => persona.is_default) ?? null);
        this.personaError.set(null);
      }
    } catch (failure) {
      if (ticket === this.latestPersonaRead) {
        this.personaError.set(toApiError(failure));
      }
    } finally {
      if (ticket === this.latestPersonaRead) {
        this.personaLoading.set(false);
      }
    }
  }

  protected genderText(persona: Persona): TextKey {
    return GENDER_TEXT[persona.grammatical_gender];
  }

  /**
   * Sends the switch's new state. While a change is saving the switch is only `aria-disabled`, never natively
   * disabled, because a disabled element loses the keyboard focus; the store refuses the overlapping change. After a
   * refusal the switch shows the value to display again; it is set by hand, because the binding does not touch the
   * element when the value it last wrote has not changed.
   */
  protected async toggleDiagnosticMode(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    if (!(await this.settings.setDiagnosticMode(input.checked))) {
      input.checked = this.settings.diagnosticMode();
    }
  }
}
