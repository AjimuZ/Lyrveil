// The size of the messages' text on this device: four steps, kept in the browser and applied through one style token.
import { DOCUMENT } from '@angular/common';
import { Injectable, inject, signal } from '@angular/core';

/** A step of the size. `normal` is the design's own. */
export type TextSizeStep = 'small' | 'normal' | 'large' | 'larger';

/** Every step with what it multiplies the messages' size by, from the smallest. */
export const TEXT_SCALES: Readonly<Record<TextSizeStep, number>> = { small: 0.9, normal: 1, large: 1.15, larger: 1.3 };
export const TEXT_SIZE_STEPS: readonly TextSizeStep[] = ['small', 'normal', 'large', 'larger'];

/** The browser storage key. Like the interface language, the choice is per browser: a phone and a PC need not agree. */
export const TEXT_SIZE_STORAGE_KEY = 'lyrveil.text-size';
/** The style token that `--ob-fs-message` and `--ob-fs-phone-message` are multiplied by (styles/tokens.scss). */
const SCALE_TOKEN = '--ob-text-scale';

/** Narrows a stored or chosen value to a step. */
export function isTextSizeStep(value: unknown): value is TextSizeStep {
  return typeof value === 'string' && Object.hasOwn(TEXT_SCALES, value);
}

/**
 * Holds the size in use. A chat measures its rows from the moment it opens (ADR 0043) and the size is chosen on another
 * route, so an open chat never holds heights of another size. Other tabs take a new size when they are loaded again.
 */
@Injectable({ providedIn: 'root' })
export class TextSize {
  private readonly document = inject(DOCUMENT);
  private readonly stepState = signal<TextSizeStep>('normal');

  readonly step = this.stepState.asReadonly();

  /** Applies the size this browser keeps, or `normal` when it keeps none or refuses to say. Never throws. */
  restore(): void {
    let stored: unknown = null;
    try {
      stored = this.document.defaultView?.localStorage.getItem(TEXT_SIZE_STORAGE_KEY);
    } catch {
      // A browser that blocks its storage shows the normal size.
    }
    this.apply(isTextSizeStep(stored) ? stored : 'normal');
  }

  /** Applies `step` and keeps it. Returns false when the browser refuses to keep it: it then lasts until a reload. */
  choose(step: TextSizeStep): boolean {
    this.apply(step);
    try {
      const storage = this.document.defaultView?.localStorage;
      storage?.setItem(TEXT_SIZE_STORAGE_KEY, step);
      return storage !== undefined;
    } catch {
      return false;
    }
  }

  private apply(step: TextSizeStep): void {
    this.stepState.set(step);
    this.document.documentElement.style.setProperty(SCALE_TOKEN, String(TEXT_SCALES[step]));
  }
}
