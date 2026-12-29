/** Einen verschluesselten Kontakt anlegen (der Browser hat ihn verschluesselt). */
import { nurVerschluesselt, weiter } from '#lib/server/durchreichen.ts';
import type { RequestHandler } from './$types';

export const POST: RequestHandler = async ({ locals, fetch, request }) =>
  weiter(locals, fetch, '/api/kontakte', { method: 'POST', json: nurVerschluesselt(await request.json()) }, 201);
