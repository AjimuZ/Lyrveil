import { randomId } from './random-id';

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

describe('randomId', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('builds a version 4 identifier when randomUUID is missing, as on a LAN address over HTTP', () => {
    const real = crypto;
    vi.stubGlobal('crypto', {
      getRandomValues: <T extends ArrayBufferView>(array: T): T => real.getRandomValues(array as never),
    });
    const first = randomId();
    expect(first).toMatch(UUID_V4);
    expect(randomId()).not.toBe(first);
  });

  it('uses randomUUID where the browser offers it', () => {
    expect(randomId()).toMatch(UUID_V4);
  });
});
