import { error } from '@sveltejs/kit';
import { weiter } from '#lib/server/durchreichen.ts';
import type { RequestHandler } from './$types';

const pfad = (id: string) => `/api/kontakte/${encodeURIComponent(id)}/bild`;

export const GET: RequestHandler = async ({ locals, fetch, params }) => weiter(locals, fetch, pfad(params.id));

export const PUT: RequestHandler = async ({ locals, fetch, request, params }) => {
  const r = ((await request.json().catch(() => null)) ?? {}) as Record<string, unknown>;
  const rumpf = typeof r.chiffre === 'string' ? { chiffre: r.chiffre } : typeof r.bild === 'string' ? { bild: r.bild } : null;
  if (!rumpf) error(400, 'bild oder chiffre fehlt');
  return weiter(locals, fetch, pfad(params.id), { method: 'PUT', json: rumpf });
};

export const DELETE: RequestHandler = async ({ locals, fetch, params }) =>
  weiter(locals, fetch, pfad(params.id), { method: 'DELETE' });
