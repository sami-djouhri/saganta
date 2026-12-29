import { error, json } from '@sveltejs/kit';
import { ApiFehler, api } from '#lib/notizen-api.ts';
import type { RequestHandler } from './$types';

export const POST: RequestHandler = async ({ locals, request, fetch }) => {
  if (!locals.user) error(401, 'Nicht angemeldet');
  try {
    return json(
      await api(locals.user, '/api/tresor/passphrase', fetch, {
        method: 'POST',
        body: JSON.stringify(await request.json()),
      }),
      { headers: { 'Cache-Control': 'no-store' } },
    );
  } catch (e) {
    // 503 bleibt 503: die Oberfläche sagt dann, dass nichts geändert wurde.
    if (e instanceof ApiFehler) error(e.status, e.detail);
    throw e;
  }
};
