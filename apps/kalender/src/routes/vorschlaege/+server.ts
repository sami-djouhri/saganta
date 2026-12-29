import { KALENDER_BFF_BASE_URL } from '$app/env/private';
import { error, json } from '@sveltejs/kit';
import { backendSecret, kalenderBffFetch, kalenderBffToken } from '#lib/kalender-bff.ts';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ locals, fetch, url }) => {
  if (!locals.user || !KALENDER_BFF_BASE_URL) error(401, 'nicht angemeldet');
  const art = url.searchParams.get('art') === 'ort' ? 'ort' : 'titel';
  const q = (url.searchParams.get('q') ?? '').trim().slice(0, 100);
  const token = kalenderBffToken(locals.user, backendSecret());
  const params = new URLSearchParams({ art, q, limit: '8' });
  try {
    return json(await kalenderBffFetch(KALENDER_BFF_BASE_URL, `/api/events/vorschlaege?${params}`, token, fetch));
  } catch {
    return json(art === 'ort' ? { orte: [] } : { titel: [] });
  }
};
