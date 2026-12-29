import { NACHRICHTEN_API_BASE_URL, NEWS_API_BASE_URL } from '$app/env/private';
import { backendSecret, newsApiFetch, newsApiToken } from '#lib/news-api.ts';

type Aufrufer = <T>(pfad: string, init?: RequestInit) => Promise<T>;

function aufrufer(basis: string, user: App.Locals['user'], fetcher: typeof fetch): Aufrufer | null {
  if (!user || !basis) return null;
  const token = newsApiToken(user, backendSecret());
  return <T>(pfad: string, init: RequestInit = {}) =>
    newsApiFetch<T>(basis, pfad, token, fetcher, {
      ...init,
      headers: init.body ? { 'Content-Type': 'application/json', ...(init.headers ?? {}) } : init.headers,
    });
}

/** Leseansicht des Kontos (`/api/leser/*` in saganta-news-api). */
export function leserFuer(user: App.Locals['user'], fetcher: typeof fetch): Aufrufer | null {
  return aufrufer(NEWS_API_BASE_URL ?? '', user, fetcher);
}

/** Engine `nachrichten`: nur noch `/api/leser/ich` und die Quellen
 *  (`/api/leser/admin/feeds`). */
export function engineFuer(user: App.Locals['user'], fetcher: typeof fetch): Aufrufer | null {
  return aufrufer(NACHRICHTEN_API_BASE_URL ?? '', user, fetcher);
}
