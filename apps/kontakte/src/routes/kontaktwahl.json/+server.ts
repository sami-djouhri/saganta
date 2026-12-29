/**
 * Kennung und Name aller Kontakte, fuer die Kontaktwahl im Saganta Lager
 * (Verliehen an, Stufe 7b). Der Browser des Lagers holt das mit dem
 * Saganta-Cookie; das Lager selbst speichert nur die Kennung.
 *
 * Oeffentlicher Pfad im Auth-Hook aus demselben Grund wie /orte.json: eine
 *   fehlende Anmeldung kommt als 401 mit Anmeldeadresse statt als 303, sonst
 *   waere sie im `fetch` nicht von „Dienst schlaeft“ zu unterscheiden.
 * Verschluesselte Kontakte kommen ohne Namen (`name: null`); der Server
 *   kann sie nicht lesen.
 */
import { json } from '@sveltejs/kit';
import { anmeldeadresseFuer } from '@saganta/auth';
import { getAuthConfig } from '#lib/server/auth.ts';
import { dienst, dienstCtx } from '#lib/server/dienst.ts';
import { lagerKoepfe, zurWahl } from '#lib/lager.ts';
import type { Kontakt } from '#lib/typen.ts';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ locals, fetch, request, url }) => {
  const koepfe = lagerKoepfe(request.headers.get('origin'));
  const ctx = dienstCtx(locals);
  if (!ctx) {
    const anmelden = anmeldeadresseFuer(getAuthConfig(), url.host);
    return json({ anmelden }, { status: 401, headers: koepfe });
  }
  try {
    const liste = await dienst<{ kontakte: Kontakt[] }>(ctx, '/api/kontakte', fetch);
    return json({ kontakte: zurWahl(liste.kontakte), adresse: url.origin }, { headers: koepfe });
  } catch {
    return json({ fehler: 'Der Kontakte-Dienst antwortet nicht.' }, { status: 502, headers: koepfe });
  }
};
