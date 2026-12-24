// A step in the browser's history that stands for something open over the screen, so that Back closes it.
import { Location } from '@angular/common';
import { DestroyRef, Injectable, inject } from '@angular/core';

/** The key of `history.state` that marks the step; the router keeps the keys it does not know. */
const MARK = 'lyrOverlay';

function isMarked(state: unknown): state is Record<string, unknown> {
  return typeof state === 'object' && state !== null && MARK in state;
}

/**
 * Lets the back button or the back gesture of a phone close an overlay instead of leaving the screen. Provide it on
 * the component of the overlay, one for each.
 *
 * `enter` adds a step with the same address, which the router ignores. When Back takes that step, `onBack` runs once
 * and the overlay closes itself. An overlay closed in any other way calls `leave`, which takes the step out again, so
 * the next Back leaves the screen as usual. A step left behind by a reload is used again instead of adding another.
 *
 * A link inside the overlay navigates with `replaceUrl`, so the new screen takes the place of the step and Back returns
 * to the screen the overlay was on. When the component goes away the step is only forgotten: by then the router
 * is on another entry.
 */
@Injectable()
export class BackStep {
  private readonly location = inject(Location);
  /** What closes the overlay; null while it is closed. */
  private onBack: (() => void) | null = null;
  /** `leave` asked the browser to go back, which happens a moment later. */
  private leaving = false;

  constructor() {
    const moves = this.location.subscribe((event) => {
      if (event.type === 'popstate' && !isMarked(event.state)) {
        this.stepGone();
      }
    });
    inject(DestroyRef).onDestroy(() => moves.unsubscribe());
  }

  /** The overlay opened. Does nothing while it is open already. */
  enter(onBack: () => void): void {
    if (this.onBack !== null) {
      return;
    }
    this.onBack = onBack;
    if (!this.leaving) {
      this.addStep();
    }
  }

  /** The overlay closed. Does nothing when Back closed it, because the step is gone already. */
  leave(): void {
    if (this.onBack === null) {
      return;
    }
    this.onBack = null;
    if (!this.leaving && isMarked(this.location.getState())) {
      this.leaving = true;
      this.location.back();
    }
  }

  private addStep(): void {
    const state = this.location.getState();
    if (!isMarked(state)) {
      this.location.go(this.location.path(true), '', { ...(typeof state === 'object' ? state : null), [MARK]: true });
    }
  }

  private stepGone(): void {
    const close = this.onBack;
    if (this.leaving) {
      // Not the user's Back but the one of `leave`. An overlay that opened again in the meantime needs a new step.
      this.leaving = false;
      if (close !== null) {
        this.addStep();
      }
      return;
    }
    this.onBack = null;
    close?.();
  }
}
