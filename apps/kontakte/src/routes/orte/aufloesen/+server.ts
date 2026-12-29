/**
 * Adresse zu Koordinate fuer einen verschluesselten Kontakt. Der Dienst fragt die
 * Adresssuche im Haus und speichert nichts; der Punkt kommt ins Chiffrat.
 */
import { error } from '@sveltejs/kit';
import { weiter } from '#lib/server/durchreichen.ts';
import type { RequestHandler } from './$types';

export const POST: RequestHandler = async ({ locals, fetch, request }) => {
  const { adresse } = (await request.json()) as { adresse?: unknown };
  if (typeof adresse !== 'string' || adresse.trim().length < 3) error(400, 'Adresse fehlt');
  return weiter(locals, fetch, '/api/orte/aufloesen', { method: 'POST', json: { adresse: adresse.slice(0, 300) } });
};
