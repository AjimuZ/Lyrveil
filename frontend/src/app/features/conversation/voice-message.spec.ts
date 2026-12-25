import { Message, Voice } from './conversation.model';
import { canTranscribeAgain, lacksTranscript, noTranscriptReason, voiceView } from './voice-message';

const voice: Voice = {
  id: 'a1',
  source: 'recorded',
  status: 'ready',
  duration_ms: 18_000,
  waveform: [10, 20],
  truncated: false,
  error_code: null,
};

function note(overrides: Partial<Message> = {}, sound: Partial<Voice> = {}): Message {
  return {
    id: 'm1',
    conversation_id: 'c1',
    seq: 1,
    author: 'user',
    kind: 'text',
    status: 'complete',
    read_state: 'sent',
    active_variant_id: 'v1',
    content: 'Ciao',
    variant_count: 1,
    edited_at: null,
    created_at: '2026-12-25T10:00:00.000Z',
    voice: { ...voice, ...sound },
    ...overrides,
  };
}
const failed = (error_code: string | null): Message => note({ status: 'failed', content: '' }, { status: 'failed', error_code });
const waiting = (job_id: string | null): Message => note({ status: 'queued', content: '', job_id }, { status: 'queued' });

describe('voice messages', () => {
  it('plays a recording in every state, and a generated voice only once it is made', () => {
    const recorded = { id: 'a1', sound: '/media/voice/a1', durationMs: 18_000, waveform: [10, 20], synthesized: false };
    expect([note(), failed('TRANSCRIPT_EMPTY'), waiting('j1')].map(voiceView)).toEqual([recorded, recorded, recorded]);

    const made = (sound: Partial<Voice>) => voiceView(note({ author: 'character' }, { source: 'synthesized', ...sound }));
    expect(made({})).toEqual({ ...recorded, synthesized: true });
    expect(made({ status: 'queued', duration_ms: null, waveform: [] })).toMatchObject({ sound: null, durationMs: 0 });
    expect(made({ status: 'failed' })).toBeNull();
    expect([voiceView(note({ voice: null })), voiceView({ ...note(), voice: undefined as never })]).toEqual([null, null]);
  });

  it('knows a recording that waits for the user from one that is still transcribed', () => {
    // Queued with no job, nothing would ever finish it.
    expect([note(), waiting('j1'), waiting(null), failed(null)].map(lacksTranscript)).toEqual([false, false, true, true]);
    expect(lacksTranscript(note({ status: 'failed', voice: null }))).toBe(false);
  });

  it('says why there is no text, also for a code it does not know, and offers to repeat only what can change', () => {
    expect(noTranscriptReason(failed('TRANSCRIPT_EMPTY'))).toBe('conv.voice.noText.empty');
    expect(noTranscriptReason(failed('SPEECH_MODEL_MISSING'))).toBe('conv.voice.noText.noModel');
    expect([failed('SPEECH_FAILED'), failed('SOMETHING_NEW'), failed(null)].map(noTranscriptReason)).toEqual(
      Array(3).fill('conv.voice.noText.failed'),
    );
    expect(noTranscriptReason(waiting(null))).toBe('conv.voice.noText.interrupted');

    const again = ['TRANSCRIPT_EMPTY', 'JOB_CANCELLED', 'AUDIO_UNREADABLE', 'CONTENT_POLICY_BLOCKED', 'REAL_PERSON_REFUSED'];
    expect(again.map((code) => canTranscribeAgain(failed(code)))).toEqual([true, true, false, false, false]);
    expect([note(), waiting('j1'), waiting(null)].map(canTranscribeAgain)).toEqual([false, false, true]);
  });
});
