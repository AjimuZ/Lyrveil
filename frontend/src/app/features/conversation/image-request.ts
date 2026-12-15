// The image progress of the conversation screen: the text and fraction of the progress events. Pure functions, so the
// rules are tested without a component. Images are asked for in words since ADR 0054, so there is no form here.
import type { TextKey } from '../../core/i18n/translator';

/** The phases of `image.progress`: the prompt stage, then ComfyUI's loading, first pass, second pass, and saving. */
export type ImagePhase = 'prompt' | 'loading' | 'sampling' | 'refining' | 'saving';

/** The latest `image.progress` of one image; `value` and `max` count the steps of a sampling or refining pass. */
export interface ImageProgress {
  readonly phase: ImagePhase;
  readonly value: number | null;
  readonly max: number | null;
}

export const PHASE_TEXT: Readonly<Record<ImagePhase, TextKey>> = {
  prompt: 'conv.image.phase.prompt',
  loading: 'conv.image.phase.loading',
  sampling: 'conv.image.phase.sampling',
  refining: 'conv.image.phase.refining',
  saving: 'conv.image.phase.saving',
};

function isPhase(value: unknown): value is ImagePhase {
  return typeof value === 'string' && Object.hasOwn(PHASE_TEXT, value);
}

function countOrNull(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : null;
}

/** Returns the progress an `image.progress` payload carries, or null when its phase is not one the screen knows. */
export function toImageProgress(data: Readonly<Record<string, unknown>>): ImageProgress | null {
  const phase = data['phase'];
  if (!isPhase(phase)) {
    return null;
  }
  return { phase, value: countOrNull(data['value']), max: countOrNull(data['max']) };
}

/** The share of a pass that is done, from 0 to 1, or null while the phase has no count (a bar is not drawn then). */
export function progressFraction(progress: ImageProgress): number | null {
  if (progress.value === null || progress.max === null || progress.max <= 0) {
    return null;
  }
  return Math.min(1, progress.value / progress.max);
}
