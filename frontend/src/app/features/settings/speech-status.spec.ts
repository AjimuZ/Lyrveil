import { VoiceAbilities } from '../conversation/conversation.model';
import { DownloadableProfile } from '../models/model-downloads.model';
import { downloadable } from '../models/model-downloads.testing';
import { speechStatus } from './speech-status';

const can = (transcription_ready: boolean, speech_ready: boolean): VoiceAbilities => ({
  enabled: true,
  replies: 'mirror',
  transcription_ready,
  speech_ready,
});
const catalog = (hears: DownloadableProfile['state'], speaks: DownloadableProfile['state']): DownloadableProfile[] => [
  downloadable('testo', { needed: true }),
  downloadable('ascolta', { kind: 'speech', task: 'transcription', state: hears }),
  downloadable('parla', { kind: 'speech', task: 'speech', state: speaks }),
];

describe('speechStatus (T-VOC-12)', () => {
  it('believes the service when it says that both models work', () => {
    expect(speechStatus(can(true, true), null)).toBe('settings.speech.ready');
    expect(speechStatus(can(true, true), catalog('missing', 'missing'))).toBe('settings.speech.ready');
  });

  it('names the model to download, also when its file is damaged', () => {
    expect(speechStatus(can(false, false), catalog('missing', 'missing'))).toBe('settings.speech.none');
    expect(speechStatus(can(false, true), catalog('size_mismatch', 'verified'))).toBe('settings.speech.noTranscription');
    expect(speechStatus(can(true, false), catalog('verified', 'missing'))).toBe('settings.speech.noVoice');
    expect(speechStatus(null, catalog('missing', 'missing'))).toBe('settings.speech.none');
  });

  it('says that the service does not answer when the files are all there', () => {
    expect(speechStatus(can(false, false), catalog('verified', 'verified'))).toBe('settings.speech.silent');
  });

  it('claims nothing while one of the two answers lacks', () => {
    expect(speechStatus(null, null)).toBe('settings.speech.hint');
    expect(speechStatus(null, catalog('verified', 'verified'))).toBe('settings.speech.hint');
    expect(speechStatus(can(false, false), null)).toBe('settings.speech.hint');
    expect(speechStatus(can(false, false), [downloadable('testo')])).toBe('settings.speech.hint');
  });
});
