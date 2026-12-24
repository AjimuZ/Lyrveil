// Typed HTTP access to the REST API under /api/v1, the only place that builds request URLs.
import { HttpClient, HttpParams, HttpResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

/** The base path of every REST route (docs/api.md). nginx proxies it to the backend. */
export const API_BASE_PATH = '/api/v1';

/**
 * Query values; `null` and `undefined` are left out, so an unset filter does not reach the URL. A list repeats the
 * parameter once per item (`status=a&status=b`) and an empty list leaves it out.
 */
export type ApiQuery = Readonly<
  Record<string, string | number | boolean | null | undefined | readonly (string | number)[]>
>;

function toParams(query: ApiQuery | undefined): HttpParams {
  let params = new HttpParams();
  for (const [name, value] of Object.entries(query ?? {})) {
    if (Array.isArray(value)) {
      for (const item of value as readonly (string | number)[]) {
        params = params.append(name, String(item));
      }
    } else if (value !== null && value !== undefined) {
      params = params.set(name, String(value));
    }
  }
  return params;
}

/**
 * Thin wrapper over `HttpClient` for the REST API. `path` starts with `/` and is relative to `API_BASE_PATH`. The
 * caller names the response type, normally one of `core/api/generated`. Failures arrive as `ApiError` through the
 * interceptor of `provideApi`. Bodies are JSON; the client sets `Content-Type: application/json` itself.
 */
@Injectable({ providedIn: 'root' })
export class ApiClient {
  private readonly http = inject(HttpClient);

  get<T>(path: string, query?: ApiQuery): Observable<T> {
    return this.http.get<T>(API_BASE_PATH + path, { params: toParams(query) });
  }

  /**
   * Reads a file answer as a blob, with the response so the caller can read `Content-Disposition`. The problem body of
   * a failure arrives as a blob too; the interceptor of `provideApi` reads it, so its `ApiError` carries the server's
   * `code` and `detail` as for any other request.
   */
  download(path: string, query?: ApiQuery): Observable<HttpResponse<Blob>> {
    return this.http.get(API_BASE_PATH + path, { params: toParams(query), observe: 'response', responseType: 'blob' });
  }

  /** `query` carries what is about the request and not in the stored body, such as `draft_job_id` of a character. */
  post<T>(path: string, body?: unknown, query?: ApiQuery): Observable<T> {
    return this.http.post<T>(API_BASE_PATH + path, body ?? null, { params: toParams(query) });
  }

  /** `query` is as for `post`, such as `base_version` of a character. */
  put<T>(path: string, body: unknown, query?: ApiQuery): Observable<T> {
    return this.http.put<T>(API_BASE_PATH + path, body, { params: toParams(query) });
  }

  patch<T>(path: string, body: unknown): Observable<T> {
    return this.http.patch<T>(API_BASE_PATH + path, body);
  }

  /** `query` carries the options of a delete, such as `delete_images` of a conversation. */
  delete<T>(path: string, query?: ApiQuery): Observable<T> {
    return this.http.delete<T>(API_BASE_PATH + path, { params: toParams(query) });
  }
}
