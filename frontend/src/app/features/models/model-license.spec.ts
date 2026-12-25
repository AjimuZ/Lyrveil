import { itemText } from './model-download-text';
import { download, item } from './model-downloads.testing';
import { licenseTerms, statedLicense } from './model-license';
import { modelNote } from './model-note';

describe('licenseTerms', () => {
  it('says what each license of the catalog forbids', () => {
    expect(licenseTerms({ id: 'a', license: 'Apache-2.0' })).toBe('models.terms.apache');
    expect(licenseTerms({ id: 'a', license: 'Not stated' })).toBe('models.terms.notStated');
    expect(licenseTerms({ id: 'a', license: 'CreativeML Open RAIL++-M' })).toBe('models.terms.openRail');
    expect(licenseTerms({ id: 'a', license: 'BigScience Open RAIL-M' })).toBe('models.terms.openRailVoice');
    expect(licenseTerms({ id: 'a', license: 'CircleStone Labs Non-Commercial License 1.2' })).toBe(
      'models.terms.nonCommercial',
    );
  });

  it('puts the terms of the card of a model before those of its license', () => {
    expect(licenseTerms({ id: 'noobai-xl-1.1', license: 'CreativeML Open RAIL++-M' })).toBe('models.terms.noobai');
  });

  it('never makes up a summary for a license it does not know', () => {
    expect(licenseTerms({ id: 'a', license: 'Some new license' })).toBe('models.terms.unknown');
  });

  it('gives no name to a license that nothing states', () => {
    expect(statedLicense('Not stated')).toBeNull();
    expect(statedLicense('Apache-2.0')).toBe('Apache-2.0');
  });
});

describe('modelNote', () => {
  it('says what to know of a second model, and nothing of the others', () => {
    expect(modelNote({ id: 'anima-aesthetic-v1.1' })).toBe('models.note.anima');
    expect(modelNote({ id: 'juggernaut-moss-v1' })).toBe('models.note.moss');
    expect(modelNote({ id: 'noobai-xl-1.1' })).toBeNull();
  });
});

describe('itemText', () => {
  it('follows the model while the download works, and the download when it stands still', () => {
    const waiting = item('img', { state: 'waiting' });
    expect(itemText(download(), item('piccolo'))).toBe('models.state.downloading');
    expect(itemText(download(), waiting)).toBe('models.state.waiting');
    expect(itemText(download({ state: 'checking' }), item('piccolo', { state: 'checking' }))).toBe('models.state.checking');
    expect(itemText(download({ state: 'paused' }), waiting)).toBe('models.state.paused');
    expect(itemText(download({ state: 'interrupted' }), item('piccolo'))).toBe('models.state.interrupted');
    expect(itemText(download({ state: 'cancelling' }), waiting)).toBe('models.state.cancelling');
  });

  it('keeps a model that arrived ready whatever the others do', () => {
    expect(itemText(download({ state: 'failed' }), item('piccolo', { state: 'ready' }))).toBe('models.state.verified');
  });

  it('marks the model that failed, or all of them when the download failed before any', () => {
    const failed = item('piccolo', { state: 'failed' });
    const waiting = item('img', { state: 'waiting' });
    expect(itemText(download({ state: 'failed', profiles: [failed, waiting] }), failed)).toBe('models.state.failed');
    expect(itemText(download({ state: 'failed', profiles: [failed, waiting] }), waiting)).toBe('models.state.waiting');
    expect(itemText(download({ state: 'failed', profiles: [waiting] }), waiting)).toBe('models.state.failed');
  });
});
