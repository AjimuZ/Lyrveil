// Registers Angular's HttpClient with the interceptor that turns every failed request into an ApiError.
import {
  HttpErrorResponse,
  HttpInterceptorFn,
  provideHttpClient,
  withInterceptors,
  withXhr,
} from '@angular/common/http';
import { EnvironmentProviders, inject, makeEnvironmentProviders } from '@angular/core';
import { Observable, catchError, from, switchMap, throwError } from 'rxjs';

import { LanPairing } from '../lan/lan-pairing';
import { toApiError } from './api-error';

/**
 * Returns the failure of a download with its problem body read: a request for a blob gets its error body as a blob
 * too, so the JSON of the problem is parsed here and the `ApiError` can carry the server's `code` and `detail`. A body
 * that is not JSON leaves the failure as it was.
 */
async function withReadableBody(error: HttpErrorResponse & { readonly error: Blob }): Promise<HttpErrorResponse> {
  try {
    const body: unknown = JSON.parse(await error.error.text());
    return new HttpErrorResponse({
      error: body,
      headers: error.headers,
      status: error.status,
      statusText: error.statusText,
      ...(error.url === null ? {} : { url: error.url }),
    });
  } catch {
    return error;
  }
}

/**
 * Rethrows any failure of a request as an `ApiError`, so callers handle one error type. Every failure is also reported
 * to `LanPairing`, which shows the pairing screen when the refusal means that this device on the home network is not
 * paired (ADR 0053). The failure of a download is rethrown once its blob body has been read; any other is rethrown at
 * once.
 */
export const apiErrorInterceptor: HttpInterceptorFn = (request, next) => {
  const pairing = inject(LanPairing);
  const fail = (error: unknown): Observable<never> => {
    const failure = toApiError(error);
    pairing.report(failure.code);
    return throwError(() => failure);
  };
  return next(request).pipe(
    catchError((error: unknown) =>
      error instanceof HttpErrorResponse && error.error instanceof Blob
        ? from(withReadableBody(error as HttpErrorResponse & { readonly error: Blob })).pipe(switchMap(fail))
        : fail(error),
    ),
  );
};

/**
 * Providers of the HTTP layer: `HttpClient` with the error interceptor. Used by `app.config.ts`. It runs on
 * `XMLHttpRequest`, because `fetch` does not tell how much of an upload has left, which a voice message on a slow
 * phone must show.
 */
export function provideApi(): EnvironmentProviders {
  return makeEnvironmentProviders([provideHttpClient(withXhr(), withInterceptors([apiErrorInterceptor]))]);
}
