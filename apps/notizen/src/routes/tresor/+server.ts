import { error, json } from '@sveltejs/kit';
import { ApiFehler, api } from '#lib/notizen-api.ts';
import type { RequestHandler } from './$types';

function weiter(e: unknown): never {
  if (e instanceof ApiFehler) error(e.status >= 500 ? 502 : e.status, e.detail);
  throw e;
}

export const GET: RequestHandler = async ({ locals, fetch }) => {
  if (!locals.user) error(401, 'Nicht angemeldet');
  try {
    return json(await api(locals.user, '/api/tresor', fetch), { headers: { 'Cache-Control': 'no-store' } });
  } catch (e) {
    weiter(e);
  }
};

export const PUT: RequestHandler = async ({ locals, request, fetch }) => {
  if (!locals.user) error(401, 'Nicht angemeldet');
  try {
    return json(
      await api(locals.user, '/api/tresor', fetch, { method: 'PUT', body: JSON.stringify(await request.json()) }),
      { status: 201 },
    );
  } catch (e) {
    weiter(e);
  }
};
