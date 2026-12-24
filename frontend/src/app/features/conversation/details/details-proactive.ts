// lyr-details-proactive: whether the character may write first in the open chat, and the rules it then follows.
import { ChangeDetectionStrategy, Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiError, toApiError } from '../../../core/api/api-error';
import { TranslatePipe } from '../../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../../core/i18n/translator';
import { ObIcon } from '../../../shared/ui/icon';
import { AppSettingsStore } from '../../settings/app-settings-store';
import { ConversationStore } from '../conversation-store';
import { MissedPolicy, ProactiveKind, ProactiveSettingsPatch, ProactiveWindow } from '../proactive-settings.model';

const HOUR = 60;
const DAY = 24 * HOUR;

/** The choices of each rule. The API takes every value of its range, so a stored value outside them joins the list. */
const INTERVAL_MINUTES = [HOUR, 2 * HOUR, 3 * HOUR, 6 * HOUR, 12 * HOUR, DAY, 2 * DAY, 3 * DAY, 7 * DAY];
const SILENCE_HOURS = [1, 3, 6, 12, 24, 48, 72, 168, 336, 720];
const PER_DAY = [1, 2, 3, 4, 5, 6];
const UNANSWERED = [1, 2, 3, 4, 5];
/** Every half hour of the day, `00:00` to `23:30`. */
const TIMES = Array.from(
  { length: 48 },
  (_, half) => `${String(Math.floor(half / 2)).padStart(2, '0')}:${half % 2 === 0 ? '00' : '30'}`,
);

const MISSED_TEXT = {
  skip: 'conv.details.proactive.missed.skip',
  deliver_once: 'conv.details.proactive.missed.deliverOnce',
  next_window: 'conv.details.proactive.missed.nextWindow',
} as const satisfies Record<MissedPolicy, TextKey>;

/** The reasons the tab offers. `scheduled_message` is left out, because nothing creates such a message yet. */
const REASONS = [
  { kind: 'inactivity_check', label: 'conv.details.proactive.kind.inactivity', hint: null },
  { kind: 'follow_up', label: 'conv.details.proactive.kind.followUp', hint: null },
  {
    kind: 'contextual_initiative',
    label: 'conv.details.proactive.kind.initiative',
    hint: 'conv.details.proactive.kind.initiativeHint',
  },
] as const satisfies readonly { kind: ProactiveKind; label: TextKey; hint: TextKey | null }[];

/** The rules drawn as one menu each. */
type MenuField = 'inactivity_hours' | 'min_interval_minutes' | 'max_per_day' | 'max_unanswered' | 'missed_policy';

interface Choice {
  readonly value: string;
  readonly text: string;
}

interface Menu {
  readonly field: MenuField;
  readonly label: TextKey;
  readonly hint: TextKey | null;
  readonly value: string;
  readonly choices: readonly Choice[];
}

/** Returns `presets` in order, with `stored` added when it is not one of them. */
function withStored(presets: readonly number[], stored: number): readonly number[] {
  return presets.includes(stored) ? presets : [...presets, stored].sort((a, b) => a - b);
}

/**
 * **Messaggi spontanei** of one chat (ADR 0086). The switch is off for a new chat; while it is on, the rules show under
 * it: **Fascia oraria**, **Motivi per scriverti** and a menu for each limit. A choice is saved at once with `PATCH
 * /conversations/{id}/proactive`, so there is no draft and no save button, and every value offered is one the server
 * accepts. While a change is saving the controls are only `aria-disabled`, which keeps the keyboard focus, and another
 * change is put back.
 *
 * A change the server refuses is put back, and so is the choice of no reason at all. A window with two equal times is not
 * sent but stays on screen until another choice is made: the arrow keys save a closed menu at every step, so one that
 * was put back could never get past the other end. The reason shows beside the control, not in the screen's banner,
 * which the phone page hides. When the global switch of **Impostazioni** is off a note says that nothing arrives, with
 * the way there. It reads the chat's settings and the application's when it is shown.
 */
@Component({
  selector: 'lyr-details-proactive',
  imports: [RouterLink, TranslatePipe, ObIcon],
  templateUrl: './details-proactive.html',
  styleUrl: './details-proactive.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DetailsProactive {
  private readonly conversation = inject(ConversationStore);
  private readonly app = inject(AppSettingsStore);
  private readonly translator = inject(Translator);

  protected readonly settings = this.conversation.proactive;
  /** The failure of the last read, or null. */
  protected readonly readError = signal<ApiError | null>(null);
  protected readonly saving = signal(false);
  /** Why the last change was not saved, and the control it belongs to; null when it was. */
  private readonly refusal = signal<{ readonly control: string; readonly text: string } | null>(null);
  /** The windows as chosen on screen while the server does not have them; null when it has. */
  private readonly unsaved = signal<readonly ProactiveWindow[] | null>(null);

  protected readonly windows = computed(() => this.unsaved() ?? this.settings()?.windows ?? []);
  protected readonly reasons = REASONS;
  protected readonly on = computed(
    () => this.settings()?.enabled ?? this.conversation.conversation()?.proactive_enabled ?? false,
  );
  /** The chat is on and the global switch is known to be off, so nothing can arrive. */
  protected readonly globallyOff = computed(() => this.on() && this.app.settings() !== null && !this.app.proactive());
  protected readonly menus = computed<readonly Menu[]>(() => {
    const settings = this.settings();
    if (settings === null) {
      return [];
    }
    return [
      ...(settings.kinds.includes('inactivity_check')
        ? [
            this.menu(
              'inactivity_hours',
              'conv.details.proactive.inactivity',
              null,
              settings.inactivity_hours,
              SILENCE_HOURS,
              (hours) => this.duration(hours * HOUR),
            ),
          ]
        : []),
      this.menu(
        'min_interval_minutes',
        'conv.details.proactive.interval',
        null,
        settings.min_interval_minutes,
        INTERVAL_MINUTES,
        (minutes) => this.duration(minutes),
      ),
      this.menu('max_per_day', 'conv.details.proactive.perDay', null, settings.max_per_day, PER_DAY, String),
      this.menu(
        'max_unanswered',
        'conv.details.proactive.unanswered',
        'conv.details.proactive.unansweredHint',
        settings.max_unanswered,
        UNANSWERED,
        String,
      ),
      {
        field: 'missed_policy',
        label: 'conv.details.proactive.missed',
        hint: 'conv.details.proactive.missedHint',
        value: settings.missed_policy,
        choices: Object.entries(MISSED_TEXT).map(([value, key]) => ({ value, text: this.translator.t(key) })),
      },
    ];
  });

  private readonly chatId = computed(() => this.conversation.conversation()?.id ?? null);

  constructor() {
    // The docked panel stays while the chat beside it changes, so each chat is read when it opens.
    effect(() => {
      if (this.chatId() !== null) {
        untracked(() => {
          this.refusal.set(null);
          this.unsaved.set(null);
          void this.load();
        });
      }
    });
  }

  /** Reads the chat's settings and the application's. Never rejects. */
  protected async load(): Promise<void> {
    this.readError.set(null);
    void this.app.load();
    try {
      await this.conversation.loadProactive();
    } catch (failure) {
      this.readError.set(toApiError(failure));
    }
  }

  /** Why the last change of `control` was not saved, or null. */
  protected refused(control: string): string | null {
    const refusal = this.refusal();
    return refusal?.control === control ? refusal.text : null;
  }

  protected async toggle(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    await this.save('switch', { enabled: input.checked }, () => (input.checked = this.on()));
  }

  protected async choose(menu: Menu, event: Event): Promise<void> {
    const select = event.target as HTMLSelectElement;
    const patch: ProactiveSettingsPatch =
      menu.field === 'missed_policy'
        ? { missed_policy: select.value as MissedPolicy }
        : { [menu.field]: Number(select.value) };
    await this.save(menu.field, patch, () => (select.value = String(this.settings()?.[menu.field] ?? '')));
  }

  /**
   * Changes one end of a window; the whole list is sent, because the server replaces it. While a window has two equal
   * times nothing is sent and the choices stay on screen, so the next one, of either end, starts from them.
   */
  protected async moveWindow(index: number, end: keyof ProactiveWindow, event: Event): Promise<void> {
    const select = event.target as HTMLSelectElement;
    const windows = this.windows().map((item, position) =>
      position === index ? { ...item, [end]: select.value } : item,
    );
    const equal = windows.findIndex((item) => item.from === item.to);
    if (equal !== -1 && !this.saving()) {
      this.unsaved.set(windows);
      this.refusal.set({ control: `window-${equal}`, text: this.translator.t('conv.details.proactive.windowEqual') });
      return;
    }
    await this.save(`window-${index}`, { windows }, () => (select.value = this.windows()[index]?.[end] ?? ''));
  }

  /** Adds or removes a reason; the last one the tab shows cannot be removed. The hidden kind stays as it is stored. */
  protected async toggleReason(kind: ProactiveKind, event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const stored = this.settings()?.kinds ?? [];
    const kinds = input.checked ? [...stored, kind] : stored.filter((item) => item !== kind);
    const restore = (): void => {
      input.checked = this.settings()?.kinds.includes(kind) ?? false;
    };
    if (!REASONS.some((reason) => kinds.includes(reason.kind))) {
      this.refuse('kinds', this.translator.t('conv.details.proactive.kindsOne'), restore);
      return;
    }
    await this.save('kinds', { kinds }, restore);
  }

  /** The title of a window: its number joins it only when the chat has several, which only the API can add. */
  protected windowTitle(index: number, count: number): string {
    return count === 1
      ? this.translator.t('conv.details.proactive.window')
      : this.translator.t('conv.details.proactive.windowNumber', { number: index + 1 });
  }

  /** The half hours, with `stored` added when it is not one of them. */
  protected timesWith(stored: string): readonly string[] {
    return TIMES.includes(stored) ? TIMES : [...TIMES, stored].sort();
  }

  /**
   * Saves `patch`. When it is not saved `restore` puts the control back by hand, because the binding does not touch an
   * element whose bound value has not changed.
   */
  private async save(control: string, patch: ProactiveSettingsPatch, restore: () => void): Promise<void> {
    if (this.saving()) {
      restore();
      return;
    }
    const chat = this.chatId();
    this.refusal.set(null);
    // A change of anything else gives up windows left with two equal times: the stored ones show again.
    this.unsaved.set(patch.windows ?? null);
    this.saving.set(true);
    try {
      await this.conversation.changeProactive(patch);
      this.unsaved.set(null);
    } catch (failure) {
      // The panel can show another chat by now, whose controls this reason is not about.
      if (chat === this.chatId()) {
        const error = toApiError(failure);
        this.refuse(control, error.detail ?? this.translator.t(error.textKey), restore);
      }
    } finally {
      this.saving.set(false);
    }
  }

  private refuse(control: string, text: string, restore: () => void): void {
    this.unsaved.set(null);
    this.refusal.set({ control, text });
    restore();
  }

  private menu(
    field: Exclude<MenuField, 'missed_policy'>,
    label: TextKey,
    hint: TextKey | null,
    stored: number,
    presets: readonly number[],
    text: (value: number) => string,
  ): Menu {
    const choices = withStored(presets, stored).map((value) => ({ value: String(value), text: text(value) }));
    return { field, label, hint, value: String(stored), choices };
  }

  /** "6 ore", "2 giorni" or, for a value only the API can set, "90 minuti". */
  private duration(minutes: number): string {
    if (minutes % DAY === 0) {
      return this.translator.plural('conv.details.proactive.days', minutes / DAY);
    }
    if (minutes % HOUR === 0) {
      return this.translator.plural('conv.details.proactive.hours', minutes / HOUR);
    }
    return this.translator.plural('conv.details.proactive.minutes', minutes);
  }
}
