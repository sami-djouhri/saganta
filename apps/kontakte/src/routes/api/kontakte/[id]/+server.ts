/** Einen verschluesselten Kontakt aendern: neues Chiffrat samt Spiegel. */
import { nurVerschluesselt, weiter } from '#lib/server/durchreichen.ts';
import type { RequestHandler } from './$types';

export const PATCH: RequestHandler = async ({ locals, fetch, request, params }) =>
  weiter(locals, fetch, `/api/kontakte/${encodeURIComponent(params.id)}`, {
    method: 'PATCH',
    json: nurVerschluesselt(await request.json()),
  });

/**
 * In den Papierkorb legen (30 Tage), wie die Aktion auf der Kontaktseite. Der
 * Browser braucht den Weg beim Zusammenfuehren verschluesselter Kontakte: dort
 * speichert er den behaltenen selbst und legt den zweiten danach weg.
 */
export const DELETE: RequestHandler = async ({ locals, fetch, params }) =>
  weiter(locals, fetch, `/api/kontakte/${encodeURIComponent(params.id)}`, { method: 'DELETE' });
