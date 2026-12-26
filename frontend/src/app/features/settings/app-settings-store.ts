// Application settings state: `GET /settings` and the changes sent with `PATCH /settings`.
import { Injectable, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { ApiError, toApiError } from '../../core/api/api-error';
import { AppSettings, AppSettingsPatch, VoiceReplies } from './app-settings.model';

/** The documented default of `proactive.max_per_day_global`, shown until the settings are read. */
const DEFAULT_PROACTIVE_DAILY_CAP = 6;

/**
 * Holds the application settings the backend has so far (`app.diagnostic_mode`, `chat.real_time`, `proactive.enabled`,
 * `proactive.max_per_day_global`, `images.auto_detect_requests`, `images.contextual_enabled`, `voice.enabled` and
 * `voice.replies`). Reads are `Readonly` signals. The server is the source of truth (docs/frontend.md, State): a change
 * shows at once as pending, the server's answer replaces it, and a refusal or a failure drops it, so the control goes
 * back to the stored value and `actionError` says why. A load that a newer one overtook is dropped; a failed load keeps
 * the previous values and sets `error`.
 */
@Injectable({ providedIn: 'root' })
export class AppSettingsStore {
  private readonly api = inject(ApiClient);
  private latestLoad = 0;

  private readonly settingsState = signal<AppSettings | null>(null);
  private readonly pendingState = signal<AppSettingsPatch | null>(null);
  private readonly loadingState = signal(true);
  private readonly errorState = signal<ApiError | null>(null);
  private readonly actionErrorState = signal<ApiError | null>(null);

  /** The stored settings, or null until the first read arrives. */
  readonly settings = this.settingsState.asReadonly();
  /** True until the first answer of the current load arrives. */
  readonly loading = this.loadingState.asReadonly();
  readonly error = this.errorState.asReadonly();
  /** The failure of the last change, or null. */
  readonly actionError = this.actionErrorState.asReadonly();
  /** True while a change waits for the server; a change asked meanwhile is refused, so changes never overlap. */
  readonly saving = computed(() => this.pendingState() !== null);
  /** The diagnostic mode to show: the pending change, else the stored value, else off (its documented default). */
  readonly diagnosticMode = computed(
    () => this.pendingState()?.['app.diagnostic_mode'] ?? this.settingsState()?.['app.diagnostic_mode'] ?? false,
  );

  /**
   * Whether characters live in real time (ADR 0061): the pending change, else the stored value, else on (its documented
   * default). An older backend that does not send the key reads as on, which is what it does.
   */
  readonly realTime = computed(
    () => this.pendingState()?.['chat.real_time'] ?? this.settingsState()?.['chat.real_time'] ?? true,
  );

  /** Whether characters may write first at all (ADR 0020): the pending change, else the stored value, else off. */
  readonly proactive = computed(
    () => this.pendingState()?.['proactive.enabled'] ?? this.settingsState()?.['proactive.enabled'] ?? false,
  );

  /** The most spontaneous messages of all chats together in a day: the pending change, else the stored value, else 6. */
  readonly proactiveDailyCap = computed(
    () =>
      this.pendingState()?.['proactive.max_per_day_global'] ??
      this.settingsState()?.['proactive.max_per_day_global'] ??
      DEFAULT_PROACTIVE_DAILY_CAP,
  );

  /** Whether a chat message that asks for a photo gets one: the pending change, else the stored value, else on. */
  readonly photoRequests = computed(
    () =>
      this.pendingState()?.['images.auto_detect_requests'] ??
      this.settingsState()?.['images.auto_detect_requests'] ??
      true,
  );

  /**
   * Whether characters may offer a photo (ADR 0117): the pending change, else the stored value, else off (its documented
   * default). An older backend that does not send the key reads as off, which is what it does.
   */
  readonly contextualPhotos = computed(
    () =>
      this.pendingState()?.['images.contextual_enabled'] ??
      this.settingsState()?.['images.contextual_enabled'] ??
      false,
  );

  /** Whether the user can send voice messages: the pending change, else the stored value, else on. */
  readonly voiceMessages = computed(
    () => this.pendingState()?.['voice.enabled'] ?? this.settingsState()?.['voice.enabled'] ?? true,
  );

  /** When characters answer with their voice: the pending change, else the stored value, else `mirror`. */
  readonly voiceReplies = computed<VoiceReplies>(
    () => this.pendingState()?.['voice.replies'] ?? this.settingsState()?.['voice.replies'] ?? 'mirror',
  );

  /** Reads the settings. */
  async load(): Promise<void> {
    const ticket = ++this.latestLoad;
    try {
      const settings = await firstValueFrom(this.api.get<AppSettings>('/settings'));
      if (ticket === this.latestLoad) {
        this.settingsState.set(settings);
        this.errorState.set(null);
      }
    } catch (failure) {
      if (ticket === this.latestLoad) {
        this.errorState.set(toApiError(failure));
      }
    } finally {
      if (ticket === this.latestLoad) {
        this.loadingState.set(false);
      }
    }
  }

  /** Turns the Memory Studio's diagnostic mode on or off. Returns whether the server stored it. */
  setDiagnosticMode(on: boolean): Promise<boolean> {
    return this.change({ 'app.diagnostic_mode': on });
  }

  /** Turns real time on or off. Returns whether the server stored it. */
  setRealTime(on: boolean): Promise<boolean> {
    return this.change({ 'chat.real_time': on });
  }

  /** Lets characters write first, or stops them in every chat at once. Returns whether the server stored it. */
  setProactive(on: boolean): Promise<boolean> {
    return this.change({ 'proactive.enabled': on });
  }

  /** Changes the daily maximum of spontaneous messages, 1 to 24. Returns whether the server stored it. */
  setProactiveDailyCap(cap: number): Promise<boolean> {
    return this.change({ 'proactive.max_per_day_global': cap });
  }

  /** Turns the recognition of photo requests on or off. Returns whether the server stored it. */
  setPhotoRequests(on: boolean): Promise<boolean> {
    return this.change({ 'images.auto_detect_requests': on });
  }

  /** Lets characters offer a photo or not. Returns whether the server stored it. */
  setContextualPhotos(on: boolean): Promise<boolean> {
    return this.change({ 'images.contextual_enabled': on });
  }

  /** Lets the user send voice messages or not. Returns whether the server stored it. */
  setVoiceMessages(on: boolean): Promise<boolean> {
    return this.change({ 'voice.enabled': on });
  }

  /** Chooses when characters answer with their voice. Returns whether the server stored it. */
  setVoiceReplies(replies: VoiceReplies): Promise<boolean> {
    return this.change({ 'voice.replies': replies });
  }

  private async change(patch: AppSettingsPatch): Promise<boolean> {
    if (this.pendingState() !== null) {
      return false;
    }
    this.actionErrorState.set(null);
    this.pendingState.set(patch);
    try {
      const settings = await firstValueFrom(this.api.patch<AppSettings>('/settings', patch));
      // A load still in flight was read before this change; its answer must not undo it.
      this.latestLoad++;
      this.settingsState.set(settings);
      this.errorState.set(null);
      this.loadingState.set(false);
      return true;
    } catch (failure) {
      this.actionErrorState.set(toApiError(failure));
      return false;
    } finally {
      this.pendingState.set(null);
    }
  }
}
