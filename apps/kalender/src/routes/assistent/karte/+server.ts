import { error, json } from '@sveltejs/kit';
import { randomUUID } from 'node:crypto';
import { ctx, fehlerText } from '#lib/server/gewohnheiten.ts';
import { kalenderBffFetch, type KalenderCalendar } from '#lib/kalender-bff.ts';
import { kalenderVorgabe, kartenAufrufe } from '#lib/assistent.ts';
import type { RequestHandler } from './$types';

/**
 * Fuehrt eine Vorschlagskarte des Assistenten aus, ueber die vorhandenen
 * BFF-Routen (`kartenAufrufe` in `$lib/assistent.ts`). Mehrere Aufrufe laufen
 * nacheinander; scheitert einer, bricht es dort ab und meldet den Grund.
 */
export const POST: RequestHandler = async ({ locals, fetch, request }) => {
  const c = ctx(locals);
  if (!c) error(401, 'nicht angemeldet');
  const roh = (await request.json().catch(() => null)) as { art?: unknown; daten?: unknown } | null;
  const art = typeof roh?.art === 'string' ? roh.art : '';
  try {
    let vorgabe: string | null = null;
    if (art === 'termin_anlegen') {
      const kalender = await kalenderBffFetch<KalenderCalendar[]>(c.base, '/api/events/calendars', c.token, fetch).catch(() => []);
      vorgabe = kalenderVorgabe(kalender);
    }
    const aufrufe = kartenAufrufe(art, roh?.daten, vorgabe, randomUUID);
    if (!aufrufe) return json({ fehler: 'Dieser Vorschlag ist unvollständig und wurde nicht ausgeführt.' }, { status: 400 });
    let antwort: string | null = null;
    for (const a of aufrufe) {
      const r = await kalenderBffFetch<{ antwort?: unknown } | undefined>(c.base, a.pfad, c.token, fetch, {
        method: a.methode,
        ...(a.rumpf ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(a.rumpf) } : {}),
      });
      // Nur die Pausenknoepfe antworten mit einem Satz fuer den Verlauf.
      if (r && typeof r.antwort === 'string') antwort = r.antwort;
    }
    return json({ ok: true, antwort });
  } catch (err) {
    return json({ fehler: fehlerText(err) }, { status: 502 });
  }
};
