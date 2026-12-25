// Whether this page is a secure context, the only one where a browser gives the microphone (ADR 0093).
import { DOCUMENT } from '@angular/common';
import { InjectionToken, inject } from '@angular/core';

/** True on `localhost` and over HTTPS, false over plain HTTP on the home network. Tests replace it. */
export const SECURE_PAGE = new InjectionToken<boolean>('SECURE_PAGE', {
  providedIn: 'root',
  factory: () => inject(DOCUMENT).defaultView?.isSecureContext ?? false,
});
