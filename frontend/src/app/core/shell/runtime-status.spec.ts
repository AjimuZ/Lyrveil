import catalog from '../../../i18n/it.json';
import { GPU_STATES } from '../../features/resources/resources.model';
import { RUNTIME_DOTS, RUNTIME_WORDS, RuntimeState, runtimeStatus, vramInGigabytes } from './runtime-status';

const vram = (used: number, total: number) => ({ device_name: 'Fake GPU', total_mib: total, used_mib: used, free_mib: total - used });

describe('runtimeStatus', () => {
  it('maps every GPU state of the orchestrator to the text and image runtimes', () => {
    const table = Object.fromEntries(GPU_STATES.map((state) => [state, runtimeStatus(state)]));
    expect(table).toEqual({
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
    });
  });

  it('never guesses a state it does not know or did not read', () => {
    expect(runtimeStatus(null)).toEqual({ text: 'unknown', image: 'unknown' });
    expect(runtimeStatus('WARMING_UP')).toEqual({ text: 'unknown', image: 'unknown' });
    expect(runtimeStatus('llm_ready')).toEqual({ text: 'unknown', image: 'unknown' });
  });

  it('says each state in Italian words and marks it with a dot modifier', () => {
    const states: RuntimeState[] = ['ready', 'starting', 'paused', 'error', 'unknown'];
    const words = states.map((state) => catalog[RUNTIME_WORDS[state]]);
    expect(words).toEqual(['Pronto', 'Si avvia…', 'In pausa', 'Non risponde', 'Non disponibile']);
    expect(states.map((state) => RUNTIME_DOTS[state])).toEqual([
      null,
      'ob-status-dot--starting',
      'ob-status-dot--paused',
      'ob-status-dot--error',
      'ob-status-dot--paused',
    ]);
  });
});

describe('vramInGigabytes', () => {
  it('gives the memory in use and the total in GB with one decimal at most, in Italian', () => {
    expect(vramInGigabytes(vram(5325, 12282))).toEqual({ used: '5,2', total: '12' });
    expect(vramInGigabytes(vram(0, 24576))).toEqual({ used: '0', total: '24' });
  });

  it('returns null when the memory is unknown', () => {
    expect(vramInGigabytes(null)).toBeNull();
    expect(vramInGigabytes(undefined)).toBeNull();
    expect(vramInGigabytes(vram(0, 0))).toBeNull();
  });
});
