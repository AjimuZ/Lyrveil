// A file the server answers: its bytes, the name it proposes, and the browser's own save step.
import type { HttpResponse } from '@angular/common/http';
import { Observable, firstValueFrom } from 'rxjs';

/** A file the server answered: its bytes and the name it proposed. */
export interface DownloadedFile {
  readonly blob: Blob;
  readonly name: string;
}

/** Returns the file name from a `Content-Disposition` header, or `fallback` without one. */
export function fileNameFrom(disposition: string | null, fallback: string): string {
  const match = /filename="?([^";]+)"?/i.exec(disposition ?? '');
  return match?.[1] ?? fallback;
}

/** Waits for a file answer (`ApiClient.download`), named by the server or else `fallbackName`. Rejects as `request` does. */
export async function downloadedFile(request: Observable<HttpResponse<Blob>>, fallbackName: string): Promise<DownloadedFile> {
  const response = await firstValueFrom(request);
  return {
    blob: response.body ?? new Blob([]),
    name: fileNameFrom(response.headers.get('Content-Disposition'), fallbackName),
  };
}

/**
 * Saves `file` through a temporary link, so the browser shows its normal download. The object URL is released right
 * after the click, because the browser has already taken the bytes by then.
 */
export function saveFile(file: DownloadedFile): void {
  const url = URL.createObjectURL(file.blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = file.name;
  link.hidden = true;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}
