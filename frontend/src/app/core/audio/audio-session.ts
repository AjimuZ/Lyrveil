// What the page tells the phone it uses its sound for, where the browser asks (Safari).

/**
 * `playback` before a note plays: after a recording an iPhone can otherwise keep the low volume of a phone call. `auto`
 * before the microphone opens, because a page that says it only plays gets none. Browsers without the setting ignore it.
 */
export function setAudioSession(type: 'playback' | 'auto', host: Navigator = navigator): void {
  const { audioSession } = host as Navigator & { audioSession?: { type: string } };
  if (audioSession !== undefined) {
    audioSession.type = type;
  }
}
