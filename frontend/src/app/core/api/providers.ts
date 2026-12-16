// Registers Angular's HttpClient with the interceptor that turns every failed request into an ApiError.
import { HttpInterceptorFn, provideHttpClient, withFetch, withInterceptors } from '@angular/common/http';
import { EnvironmentProviders, inject, makeEnvironmentProviders } from '@angular/core';
import { catchError, throwError } from 'rxjs';

import { LanPairing } from '../lan/lan-pairing';
import { toApiError } from './api-error';

/**
 * Rethrows any failure of a request as an `ApiError`, so callers handle one error type. Every failure is also reported
 * to `LanPairing`, which shows the pairing screen when the refusal means that this device on the home network is not
 * paired (ADR 0053).
 */
export const apiErrorInterceptor: HttpInterceptorFn = (request, next) => {
  const pairing = inject(LanPairing);
  return next(request).pipe(
    catchError((error: unknown) => {
      const failure = toApiError(error);
      pairing.report(failure.code);
      return throwError(() => failure);
    }),
  );
};

/** Providers of the HTTP layer: `HttpClient` on `fetch`, with the error interceptor. Used by `app.config.ts`. */
export function provideApi(): EnvironmentProviders {
  return makeEnvironmentProviders([provideHttpClient(withFetch(), withInterceptors([apiErrorInterceptor]))]);
}
