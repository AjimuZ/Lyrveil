// Downloads the chats as a Markdown file for reading: one of them, or all together.
import { Injectable, inject } from '@angular/core';

import { ApiClient } from '../../core/api/api-client';
import { downloadedFile, saveFile } from '../../core/files/downloaded-file';
import { Translator } from '../../core/i18n/translator';

@Injectable({ providedIn: 'root' })
export class ChatDownload {
  private readonly api = inject(ApiClient);
  private readonly translator = inject(Translator);

  /**
   * Gives the browser the file of `conversationId`, or of every chat when it is null, with its headings in the language
   * of the interface. Resolves once the whole file has arrived, and rejects as `ApiClient` does.
   */
  async save(conversationId: string | null): Promise<void> {
    const path = conversationId === null ? '/conversations/export' : `/conversations/${encodeURIComponent(conversationId)}/export`;
    saveFile(await downloadedFile(this.api.download(path, { language: this.translator.language() }), 'chat.md'));
  }
}
