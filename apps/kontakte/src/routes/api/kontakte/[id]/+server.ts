/** Einen verschluesselten Kontakt aendern: neues Chiffrat samt Spiegel. */
import { nurVerschluesselt, weiter } from '$lib/server/durchreichen';
import type { RequestHandler } from './$types';

export const PATCH: RequestHandler = async ({ locals, fetch, request, params }) =>
  weiter(locals, fetch, `/api/kontakte/${encodeURIComponent(params.id)}`, {
    method: 'PATCH',
    json: nurVerschluesselt(await request.json()),
  });
