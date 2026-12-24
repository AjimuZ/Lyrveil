import { fileNameFrom } from './downloaded-file';

describe('fileNameFrom', () => {
  it('reads a quoted name and falls back without a header', () => {
    expect(fileNameFrom('attachment; filename="mara.lyrveil.png"', 'x.png')).toBe('mara.lyrveil.png');
    expect(fileNameFrom(null, 'x.json')).toBe('x.json');
  });
});
