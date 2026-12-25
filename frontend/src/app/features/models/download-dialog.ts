// lyr-download-dialog: the license, the size and the free space of the models to download, and the acceptance that starts
// the download. Shared by every view that offers one.
import { ChangeDetectionStrategy, Component, computed, inject, output, signal } from '@angular/core';

import { sizeText } from '../../core/i18n/size-text';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { ObDialog } from '../../shared/ui/dialog';
import { ModelDownloadsStore } from './model-downloads-store';
import { DownloadableProfile, missingBytes } from './model-downloads.model';
import { licenseTerms, statedLicense } from './model-license';

/**
 * A modal `ob-dialog` opened by `open(ids)` with catalog identifiers: **Scaricare da Internet?**, then for each model its
 * name, the bytes that are still missing, its license with the link of the catalog and one line of what it forbids, and
 * below them the total beside the space that a download may use. Nothing is fetched before **Accetto e scarico**, which
 * records the acceptance and starts one download of all of them. Without the space the button does nothing and a line
 * says why; when the space cannot be read, the server decides.
 *
 * Opening reads the overview again, for the space and for what an earlier download left. A failed read or a refusal keeps
 * the dialog open with the reason. Once the download is open the dialog closes and `started` fires: the button that opened it
 * is often gone by then, so the host moves the focus to what it shows of the download. The host holds
 * `ModelDownloadsStore`.
 */
@Component({
  selector: 'lyr-download-dialog',
  imports: [TranslatePipe, ObDialog],
  templateUrl: './download-dialog.html',
  styleUrl: './download-dialog.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DownloadDialog {
  /** Fires when the server opened the download, after the dialog closed. */
  readonly started = output();

  protected readonly store = inject(ModelDownloadsStore);
  private readonly translator = inject(Translator);

  /** The models the dialog asks about; it is open while there are some. */
  protected readonly ids = signal<readonly string[]>([]);

  private readonly profiles = computed(() =>
    this.ids()
      .map((id) => this.store.profiles()?.find((profile) => profile.id === id))
      .filter((profile): profile is DownloadableProfile => profile !== undefined),
  );
  protected readonly models = computed(() =>
    this.profiles().map((profile) => ({
      id: profile.id,
      name: profile.display_name,
      size: this.size(missingBytes(profile)),
      license: statedLicense(profile.license),
      url: profile.license_url,
      terms: licenseTerms(profile),
    })),
  );
  protected readonly needed = computed(() => this.profiles().reduce((sum, profile) => sum + missingBytes(profile), 0));
  protected readonly availableText = computed(() => {
    const available = this.store.available();
    return available === null ? this.translator.t('resources.unknown') : this.size(available);
  });
  protected readonly noSpace = computed(() => {
    const available = this.store.available();
    return available !== null && this.needed() > available;
  });
  /** Whether **Accetto e scarico** may be pressed: every license is on screen and the space is enough. */
  protected readonly ready = computed(
    () => !this.store.busy() && !this.noSpace() && this.profiles().length === this.ids().length,
  );

  /** Asks about the models. Does nothing while a command is still running. */
  open(ids: readonly string[]): void {
    if (this.store.busy()) {
      return;
    }
    this.store.clearActionError();
    this.ids.set(ids);
    void this.store.refresh();
  }

  /** The dialog closed: by Esc, a click on the backdrop or **Annulla**. */
  protected openChanged(open: boolean): void {
    if (!open) {
      this.ids.set([]);
      this.store.clearActionError();
    }
  }

  /** **Annulla**. It waits while the start is on its way: the download would open all the same. */
  protected dismiss(): void {
    if (!this.store.busy()) {
      this.openChanged(false);
    }
  }

  protected async accept(): Promise<void> {
    if (!this.ready()) {
      return;
    }
    if (await this.store.start(this.ids())) {
      this.ids.set([]);
      this.started.emit();
    }
  }

  protected size(bytes: number): string {
    return sizeText(bytes, this.translator.locale());
  }
}
