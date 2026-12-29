import { error, json } from '@sveltejs/kit';
import { ApiFehler, api } from '#lib/notizen-api.ts';
import type { NotizKurz } from '#lib/types.ts';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ locals, fetch }) => {
  if (!locals.user) error(401, 'Nicht angemeldet');
  try {
    const alle = await api<NotizKurz[]>(locals.user, '/api/notizen?limit=500&archivierte=true', fetch);
    return json(
      alle.map((n) => (n.privat ? n : { ...n, ausschnitt: '' })),
      { headers: { 'Cache-Control': 'no-store' } },
    );
  } catch (e) {
    if (e instanceof ApiFehler) error(e.status >= 500 ? 502 : e.status, e.detail);
    throw e;
  }
};
