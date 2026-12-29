import { KALENDER_BFF_BASE_URL } from '$app/env/private';
import { error, json } from '@sveltejs/kit';
import { backendSecret, kalenderBffFetch, kalenderBffToken } from '#lib/kalender-bff.ts';
import { fehlerText } from '#lib/server/gewohnheiten.ts';
import { alsZeitbudget, pruefeAnfrage } from '#lib/zeitbudget.ts';
import type { RequestHandler } from './$types';

function ctx(locals: App.Locals) {
  if (!locals.user || !KALENDER_BFF_BASE_URL) error(401, 'nicht angemeldet');
  return { base: KALENDER_BFF_BASE_URL, token: kalenderBffToken(locals.user, backendSecret()) };
}

export const GET: RequestHandler = async ({ locals, fetch }) => {
  const c = ctx(locals);
  try {
    const daten = alsZeitbudget(await kalenderBffFetch(c.base, '/api/planung/zeitbudget', c.token, fetch));
    if (!daten) return json({ fehler: 'Der Kalender hat keine lesbare Zeitverteilung geliefert.' }, { status: 502 });
    return json({ daten });
  } catch (err) {
    return json({ fehler: fehlerText(err) }, { status: 502 });
  }
};

export const POST: RequestHandler = async ({ locals, fetch, request }) => {
  const c = ctx(locals);
  const roh = (await request.json().catch(() => null)) as { speichern?: unknown; anfrage?: unknown } | null;
  const geprueft = pruefeAnfrage(roh?.anfrage);
  if ('fehler' in geprueft) return json({ fehler: geprueft.fehler }, { status: 400 });
  const speichern = roh?.speichern === true;
  try {
    const antwort = await kalenderBffFetch(
      c.base,
      speichern ? '/api/planung/zeitbudget' : '/api/planung/zeitbudget/vorschau',
      c.token,
      fetch,
      {
        method: speichern ? 'PUT' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(geprueft.anfrage),
      },
    );
    const daten = alsZeitbudget(antwort);
    if (!daten) return json({ fehler: 'Der Kalender hat keine lesbare Zeitverteilung geliefert.' }, { status: 502 });
    return json({ daten });
  } catch (err) {
    return json({ fehler: fehlerText(err) }, { status: 502 });
  }
};
