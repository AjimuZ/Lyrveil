// What the page tells the phone it uses its sound for, where the browser asks (Safari).

/**
 * `playback` before a note plays: after a recording an iPhone can otherwise keep the low volume of a phone call. `auto`
 * before the microphone opens, because a page that says it only plays gets none. `ambient` before a sound effect: it obeys
 * the silent switch of the phone and is heard over the music of another app, which goes on. Browsers without the setting
 * ignore it.
 */
export function setAudioSession(type: 'playback' | 'auto' | 'ambient', host: Navigator = navigator): void {
  const { audioSession } = host as Navigator & { audioSession?: { type: string } };
  if (audioSession !== undefined) {
    audioSession.type = type;
  }
}
