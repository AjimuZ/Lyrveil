// The AI runtimes in plain words: what the GPU state means for the text model and the image model, and the card's
// memory in gigabytes. The settings hub uses it now and the shell's status block (P13.6) will.
import { TextKey } from '../i18n/translator';
import { GPU_STATES, GpuStateName, VramInfo } from '../../features/resources/resources.model';

/**
 * What one runtime is doing, as the user reads it. `ready`: its model is in the card and answers (also while it
 * works). `starting`: its model is being loaded, or the orchestrator is taking the card back after a failure.
 * `paused`: its model is not in the card; the card holds the other model or none, and the next request loads it.
 * `error`: the card does not answer. `unknown`: no state was read, or the orchestrator sent a name this build does not
 * know; it is never guessed.
 */
export type RuntimeState = 'ready' | 'starting' | 'paused' | 'error' | 'unknown';

/** The two runtimes that share the card, one at a time (docs/gpu-orchestration.md). */
export interface RuntimeStatus {
  readonly text: RuntimeState;
  readonly image: RuntimeState;
}

const RUNTIMES: Readonly<Record<GpuStateName, RuntimeStatus>> = {
  IDLE: { text: 'paused', image: 'paused' },
  LOADING_LLM: { text: 'starting', image: 'paused' },
  LLM_READY: { text: 'ready', image: 'paused' },
  GENERATING_TEXT: { text: 'ready', image: 'paused' },
  UNLOADING_LLM: { text: 'paused', image: 'paused' },
  LOADING_IMAGE: { text: 'paused', image: 'starting' },
  IMAGE_READY: { text: 'paused', image: 'ready' },
  GENERATING_IMAGE: { text: 'paused', image: 'ready' },
  UNLOADING_IMAGE: { text: 'paused', image: 'paused' },
  RECOVERING: { text: 'starting', image: 'starting' },
  ERROR: { text: 'error', image: 'error' },
};

const UNKNOWN: RuntimeStatus = { text: 'unknown', image: 'unknown' };

/** The catalog word of each state: "Pronto", "Si avvia…", "In pausa", "Non risponde", "Non disponibile". */
export const RUNTIME_WORDS = {
  ready: 'runtime.ready',
  starting: 'runtime.starting',
  paused: 'runtime.paused',
  error: 'runtime.error',
  unknown: 'resources.unknown',
} as const satisfies Record<RuntimeState, TextKey>;

/**
 * The modifier of the global `.ob-status-dot` for each state; null keeps its default green. The dot only repeats the
 * word next to it (design-system.md: color never carries meaning alone).
 */
export const RUNTIME_DOTS = {
  ready: null,
  starting: 'ob-status-dot--starting',
  paused: 'ob-status-dot--paused',
  error: 'ob-status-dot--error',
  unknown: 'ob-status-dot--paused',
} as const satisfies Record<RuntimeState, string | null>;

/** Maps the orchestrator's GPU state, from the last `gpu.state` event or read, to the state of each runtime. */
export function runtimeStatus(gpuState: string | null): RuntimeStatus {
  const known = GPU_STATES.find((state) => state === gpuState);
  return known === undefined ? UNKNOWN : RUNTIMES[known];
}

/**
 * The card's memory in use and in total, in GB (1024 MiB) with at most one decimal in `locale` (Italian by default),
 * or null if unknown.
 */
export function vramInGigabytes(
  vram: VramInfo | null | undefined,
  locale = 'it-IT',
): { readonly used: string; readonly total: string } | null {
  if (vram === null || vram === undefined || !(vram.total_mib > 0)) {
    return null;
  }
  const format = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 });
  return { used: format.format(vram.used_mib / 1024), total: format.format(vram.total_mib / 1024) };
}
