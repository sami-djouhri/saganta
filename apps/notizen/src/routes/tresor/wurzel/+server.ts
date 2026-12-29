import { error, json } from '@sveltejs/kit';
import { ApiFehler, api } from '#lib/notizen-api.ts';
import type { RequestHandler } from './$types';

export const PUT: RequestHandler = async ({ locals, request, fetch }) => {
  if (!locals.user) error(401, 'Nicht angemeldet');
  try {
    return json(
      await api(locals.user, '/api/tresor/wurzel', fetch, {
        method: 'PUT',
        body: JSON.stringify(await request.json()),
      }),
      { status: 201, headers: { 'Cache-Control': 'no-store' } },
    );
  } catch (e) {
    // 409 (gibt es schon) und 503 (nichts angelegt) bleiben, was sie sind.
    if (e instanceof ApiFehler) error(e.status, e.detail);
    throw e;
  }
};
