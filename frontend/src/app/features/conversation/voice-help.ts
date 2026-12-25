// lyr-voice-help: why there is no recording, what to do about it, and a sound file in its place.
import { ChangeDetectionStrategy, Component, inject, output } from '@angular/core';
import { RouterLink } from '@angular/router';

import { MicrophoneProblem } from '../../core/audio/voice-recorder';
import { SoundProblem } from '../../core/audio/wav-encoder';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey } from '../../core/i18n/translator';
import { PHONE } from '../../core/shell/phone';
import { ObDialog } from '../../shared/ui/dialog';
import { VoiceInput } from './voice-input';

const PROBLEM_TEXT = {
  insecure: 'conv.voice.no.insecure',
  unsupported: 'conv.voice.no.unsupported',
  denied: 'conv.voice.no.denied',
  blocked: 'conv.voice.no.blocked',
  system: 'conv.voice.no.system',
  missing: 'conv.voice.no.missing',
  busy: 'conv.voice.no.busy',
  failed: 'conv.voice.no.failed',
} as const satisfies Record<MicrophoneProblem, TextKey>;

const FILE_TEXT = {
  tooShort: 'conv.voice.file.tooShort',
  tooLong: 'conv.voice.file.tooLong',
  unreadable: 'conv.voice.file.unreadable',
} as const satisfies Record<SoundProblem, TextKey>;

/** For `audio/*` an iPhone offers its camera, because it has no recorder to offer. A list of sounds leads to the files. */
const IPHONE_SOUNDS = '.m4a,.mp3,.wav,.aac,.caf,audio/x-m4a,audio/mpeg,audio/wav';

/**
 * The dialog that opens when there is no recording (`VoiceInput.help`). It says the reason, and offers what can change
 * it: **Riprova**, which asks again from the tap as an iPhone wants, or the page **Microfono dal telefono** where the
 * page is not secure. In every case a sound file made by another app can be sent: it is heard first, as a recording is.
 * One that cannot be used opens the dialog again with the reason.
 *
 * `closed` tells that the user closed it, and not that a recording takes its place.
 */
@Component({
  selector: 'lyr-voice-help',
  imports: [RouterLink, TranslatePipe, ObDialog],
  templateUrl: './voice-help.html',
  styleUrl: './voice-help.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class VoiceHelp {
  readonly closed = output();

  protected readonly voice = inject(VoiceInput);
  protected readonly phone = inject(PHONE);
  protected readonly accept = this.phone === 'iphone' ? IPHONE_SOUNDS : 'audio/*';
  protected readonly problemText = PROBLEM_TEXT;
  protected readonly fileText = FILE_TEXT;

  protected openChanged(open: boolean): void {
    if (!open) {
      this.close();
    }
  }

  protected close(): void {
    this.voice.dismiss();
    this.closed.emit();
  }

  protected picked(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.item(0) ?? null;
    // The same file can then be chosen again.
    input.value = '';
    if (file !== null) {
      void this.voice.choose(file);
    }
  }
}
