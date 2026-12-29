import { error, json } from '@sveltejs/kit';
import { ctx, fehlerText } from '#lib/server/gewohnheiten.ts';
import { kalenderBffFetch } from '#lib/kalender-bff.ts';
import { alsAntwort, KANN, pruefeFrage } from '#lib/assistent.ts';
import { auftragsbuch } from '#lib/server/auftraege.ts';
import type { RequestHandler } from './$types';

/**
 * Fragen an den Assistenten (`POST /api/assistent` am kalender-bff), als Auftrag.
 *
 * POST startet und antwortet sofort mit `{ auftrag }`; GET `?auftrag=…` liefert
 * den Stand (`laeuft`, `fertig` mit der Antwort, `fehler`). Begruendung in
 * `$lib/server/auftraege.ts`: das Modell braucht bis zu drei Minuten, und eine
 * einzige lange Anfrage hing an jeder Zeitgrenze dazwischen. Feste Regeln im
 * BFF beantworten viele Saetze in Millisekunden; die erste Abfrage kommt
 * deshalb schon nach einer Viertelsekunde.
 */
export const POST: RequestHandler = async ({ locals, fetch, request }) => {
  const c = ctx(locals);
  if (!c || !locals.user) error(401, 'nicht angemeldet');
  const frage = pruefeFrage(await request.json().catch(() => null));
  if ('fehler' in frage) return json({ fehler: frage.fehler }, { status: 400 });
  const id = auftragsbuch.starten(locals.user.sub, async () => {
    try {
      const roh = await kalenderBffFetch(c.base, '/api/assistent', c.token, fetch, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ nachricht: frage.nachricht, verlauf: frage.verlauf, app: 'kalender', kann: KANN }),
      });
      const antwort = alsAntwort(roh);
      if (!antwort) return { status: 502, rumpf: { fehler: 'Der Assistent hat keine lesbare Antwort geliefert.' } };
      return { status: 200, rumpf: antwort };
    } catch (err) {
      return { status: 502, rumpf: { fehler: fehlerText(err) } };
    }
  });
  if (!id) return json({ fehler: 'Es laufen schon drei Fragen, bitte kurz warten.' }, { status: 429 });
  return json({ auftrag: id }, { status: 202 });
};

export const GET: RequestHandler = async ({ locals, url }) => {
  if (!ctx(locals) || !locals.user) error(401, 'nicht angemeldet');
  const id = url.searchParams.get('auftrag') ?? '';
  const a = auftragsbuch.abrufen(locals.user.sub, id);
  if (!a) return json({ fehler: 'Auftrag unbekannt oder abgelaufen.' }, { status: 404 });
  if (a.zustand === 'laeuft') return json({ zustand: 'laeuft', sekunden: a.sekunden });
  if (a.zustand === 'fehler') return json({ zustand: 'fehler', fehler: a.fehler, sekunden: a.sekunden });
  return json({ zustand: 'fertig', antwort: a.ergebnis, sekunden: a.sekunden });
};
