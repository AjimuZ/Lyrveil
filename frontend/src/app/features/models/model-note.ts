// What to know of a catalog model before choosing it, in one line of the interface language, when the size, the license
// and the state on its row do not say it. Only the models that are a choice beside a default have one (ADR 0108).
import { TextKey } from '../../core/i18n/translator';

const BY_PROFILE: Readonly<Record<string, TextKey>> = {
  'anima-aesthetic-v1.1': 'models.note.anima',
  'juggernaut-moss-v1': 'models.note.moss',
};

/** The line about the profile, or null when there is nothing to add. */
export function modelNote(profile: { readonly id: string }): TextKey | null {
  return BY_PROFILE[profile.id] ?? null;
}
