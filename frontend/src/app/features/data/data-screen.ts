// The Dati screen (docs/frontend.md, screen 13): the backups kept, a backup made now, how to restore one, and the
// download of every chat as text.
import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiError, toApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { PAIRING_LOCATION, isLocalHost } from '../../core/lan/lan-pairing';
import { ObIcon } from '../../shared/ui/icon';
import { ObPill } from '../../shared/ui/pill';
import { ChatDownload } from '../chats/chat-download';
import { BackupsStore } from './backups-store';

const MEGABYTE = 1024 ** 2;
const GIGABYTE = 1024 ** 3;
/** Where Lyrveil copies the backups on Windows when `LYRVEIL_BACKUP_DIR` is empty (docs/operations.md). */
const WINDOWS_FOLDER = 'Documents\\Lyrveil\\backups';

/**
 * The backups with their time, size and whether a deletion made them stale, **Fai un backup adesso**, where the files
 * are, and the restore command as text. Nothing here restores, downloads or deletes a backup (ADR 0089): one file holds
 * every chat and photo, and restoring stops Lyrveil. **Scarica tutte le chat** saves their text alone, for reading. It
 * stands only on the computer Lyrveil runs on: a paired phone is told that it can download one chat at a time.
 */
@Component({
  selector: 'lyr-data-screen',
  imports: [RouterLink, TranslatePipe, ObIcon, ObPill],
  providers: [BackupsStore],
  templateUrl: './data-screen.html',
  styleUrl: './data-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DataScreen implements OnInit {
  protected readonly store = inject(BackupsStore);
  private readonly translator = inject(Translator);
  private readonly download = inject(ChatDownload);

  /** Whether this is the computer Lyrveil runs on; the server refuses every chat at once to any other device. */
  protected readonly onThePc = isLocalHost(inject(PAIRING_LOCATION)?.hostname ?? 'localhost');
  protected readonly downloading = signal(false);
  /** Whether the file of the last download arrived. */
  protected readonly downloaded = signal(false);
  protected readonly downloadError = signal<ApiError | null>(null);

  protected readonly folder = `%USERPROFILE%\\${WINDOWS_FOLDER}`;

  protected readonly backups = computed(() => {
    const locale = this.translator.locale();
    const dates = new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short' });
    return (this.store.list()?.items ?? []).map((item) => ({
      name: item.name,
      createdAt: item.created_at,
      date: dates.format(new Date(item.created_at)),
      size: sizeText(item.bytes, locale),
      stale: item.stale,
    }));
  });

  /** Whether some backup may still hold something that was deleted for good. */
  protected readonly anyStale = computed(() => this.backups().some((backup) => backup.stale));

  /** The restore command for PowerShell, with the newest backup as the example. */
  protected readonly restoreCommand = computed(() => {
    const name = this.backups()[0]?.name ?? 'lyrveil-….tar';
    return `.\\scripts\\lyrveil.cmd restore "$env:USERPROFILE\\${WINDOWS_FOLDER}\\${name}"`;
  });

  ngOnInit(): void {
    void this.store.load();
  }

  /** **Scarica tutte le chat**, one download at a time. */
  protected async downloadChats(): Promise<void> {
    if (this.downloading()) {
      return;
    }
    this.downloading.set(true);
    this.downloaded.set(false);
    this.downloadError.set(null);
    try {
      await this.download.save(null);
      this.downloaded.set(true);
    } catch (failure) {
      this.downloadError.set(toApiError(failure));
    } finally {
      this.downloading.set(false);
    }
  }
}

/** The size in megabytes, or in gigabytes from 1024 MB on, as Windows counts them, with at most one decimal. */
function sizeText(bytes: number, locale: string): string {
  const [value, unit] = bytes < GIGABYTE ? [bytes / MEGABYTE, 'megabyte'] : [bytes / GIGABYTE, 'gigabyte'];
  return new Intl.NumberFormat(locale, { style: 'unit', unit, maximumFractionDigits: 1 }).format(value);
}
