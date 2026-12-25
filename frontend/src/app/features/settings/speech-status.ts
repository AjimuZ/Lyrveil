// What the settings say about the two models of the voice messages: whether they can work now, and what is in the way.
import { TextKey } from '../../core/i18n/translator';
import { VoiceAbilities } from '../conversation/conversation.model';
import { DownloadableProfile } from '../models/model-downloads.model';

/**
 * Returns the line that says how the two speech models are. What the speech service says of itself comes first; when one
 * of the two cannot work, `profiles` (the catalog, null until it is read) tells whether a file is missing, which only a
 * download changes, or the files are there and the service is not. While that is not known the line says what the
 * models are for.
 */
export function speechStatus(
  abilities: VoiceAbilities | null,
  profiles: readonly DownloadableProfile[] | null,
): TextKey {
  if (abilities?.transcription_ready === true && abilities.speech_ready) {
    return 'settings.speech.ready';
  }
  const models = (profiles ?? []).filter((profile) => profile.kind === 'speech');
  const lacks = (task: DownloadableProfile['task']): boolean =>
    models.some((model) => model.task === task && model.state !== 'verified');
  if (lacks('transcription')) {
    return lacks('speech') ? 'settings.speech.none' : 'settings.speech.noTranscription';
  }
  if (lacks('speech')) {
    return 'settings.speech.noVoice';
  }
  return abilities === null || models.length === 0 ? 'settings.speech.hint' : 'settings.speech.silent';
}
