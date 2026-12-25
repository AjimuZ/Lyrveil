// The words of a model download that more than one view shows.
import { TextKey } from '../../core/i18n/translator';
import { DownloadItem, ModelDownload } from './model-downloads.model';

/**
 * The state of one model of the open download, in the words of the list of models. The texts take `{percent}`. A model
 * that arrived is ready whatever the others do. When the download failed before any model did, all of them failed.
 */
export function itemText(download: ModelDownload, item: DownloadItem): TextKey {
  if (item.state === 'ready') {
    return 'models.state.verified';
  }
  switch (download.state) {
    case 'paused':
      return 'models.state.paused';
    case 'interrupted':
      return 'models.state.interrupted';
    case 'cancelling':
      return 'models.state.cancelling';
    case 'failed':
      return item.state === 'failed' || download.profiles.every((other) => other.state !== 'failed')
        ? 'models.state.failed'
        : 'models.state.waiting';
    default:
      return item.state === 'downloading'
        ? 'models.state.downloading'
        : item.state === 'checking'
          ? 'models.state.checking'
          : 'models.state.waiting';
  }
}
