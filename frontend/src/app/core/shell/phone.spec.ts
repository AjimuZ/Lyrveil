import { phoneOf } from './phone';

describe('phoneOf', () => {
  it('tells an iPhone, an iPad that calls itself a Mac, an Android phone and a computer', () => {
    const of = (userAgent: string, maxTouchPoints = 0) => phoneOf({ userAgent, maxTouchPoints });
    expect(of('Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) Safari/604.1', 5)).toBe('iphone');
    expect(of('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/26.0 Safari/605.1.15', 5)).toBe('iphone');
    expect(of('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/26.0 Safari/605.1.15')).toBeNull();
    expect(of('Mozilla/5.0 (Linux; Android 10; K) Chrome/145.0.0.0 Mobile Safari/537.36', 5)).toBe('android');
    expect(of('Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/145.0.0.0 Safari/537.36', 10)).toBeNull();
  });
});
