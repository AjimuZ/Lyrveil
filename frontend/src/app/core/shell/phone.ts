// Which kind of phone this is, for the few places where the two work differently and must be explained differently.
import { DOCUMENT } from '@angular/common';
import { InjectionToken, inject } from '@angular/core';

/** `iphone` is an iPad too. Null is a computer, or a phone that does not say. */
export type Phone = 'iphone' | 'android' | null;

/** Reads the kind from what the browser says about itself. An iPad says that it is a Mac, which has no touch screen. */
export function phoneOf(browser: Pick<Navigator, 'userAgent' | 'maxTouchPoints'>): Phone {
  const { userAgent, maxTouchPoints } = browser;
  if (/iPhone|iPad|iPod/.test(userAgent) || (userAgent.includes('Macintosh') && maxTouchPoints > 1)) {
    return 'iphone';
  }
  return userAgent.includes('Android') ? 'android' : null;
}

export const PHONE = new InjectionToken<Phone>('PHONE', {
  providedIn: 'root',
  factory: () => {
    const browser = inject(DOCUMENT).defaultView?.navigator;
    return browser === undefined ? null : phoneOf(browser);
  },
});
