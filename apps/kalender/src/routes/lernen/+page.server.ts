import { fail, redirect, type RequestEvent } from '@sveltejs/kit';
import { kalenderBffFetch } from '#lib/kalender-bff.ts';
import { neuesZiel, terminZuruecknehmen, zielAendern, type Lernziel } from '#lib/lernziel.ts';
import { ctx, fehlerText, gewohnheitAktionen, gewohnheitenLaden } from '#lib/server/gewohnheiten.ts';
import type { Actions, PageServerLoad } from './$types';

interface Liste {
  ziele: Lernziel[];
  abgeschlossen?: Lernziel[];
  kapazitaet_stunden_woche: number;
}

export const load: PageServerLoad = async ({ locals, fetch }) => {
  const c = ctx(locals);
  if (!c) redirect(303, '/');
  const [liste, g] = await Promise.all([
    kalenderBffFetch<Liste>(c.base, '/api/planung/lernziele?abgeschlossen=true', c.token, fetch).catch(
      (err: unknown) => fehlerText(err),
    ),
    gewohnheitenLaden(c, fetch),
  ]);
  const ok = typeof liste !== 'string';
  return {
    ziele: ok ? liste.ziele : [],
    abgeschlossen: ok ? (liste.abgeschlossen ?? []) : [],
    kapazitaet: ok ? liste.kapazitaet_stunden_woche : null,
    fehler: ok ? g.fehler : liste,
    gewohnheiten: g.gewohnheiten.filter((h) => h.category === 'lernen'),
    quellen: g.quellen,
  };
};

async function schreiben(
  event: RequestEvent,
  methode: 'POST' | 'PUT' | 'DELETE',
  pfad: string,
  rumpf: Record<string, unknown> | null,
  ok: string,
  id: string,
) {
  const c = ctx(event.locals);
  if (!c) return fail(401, { fehler: 'nicht angemeldet', id: '' });
  try {
    await kalenderBffFetch(c.base, pfad, c.token, event.fetch, {
      method: methode,
      ...(rumpf ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(rumpf) } : {}),
    });
  } catch (err) {
    return fail(400, { fehler: fehlerText(err), id });
  }
  return { gespeichert: ok, id: '' };
}

function zielPfad(id: string): string {
  return `/api/planung/lernziele/${encodeURIComponent(id)}`;
}

export const actions: Actions = {
  ...gewohnheitAktionen,

  zielAnlegen: async (event) => {
    const r = neuesZiel(await event.request.formData());
    if ('fehler' in r) return fail(400, { fehler: r.fehler, id: 'ziel-neu' });
    return schreiben(event, 'POST', '/api/planung/lernziele', r.daten, String(r.daten.titel), 'ziel-neu');
  },

  zielAendern: async (event) => {
    const fd = await event.request.formData();
    const id = String(fd.get('id') ?? '');
    if (!id) return fail(400, { fehler: 'Kennung fehlt.', id: '' });
    const r = zielAendern(fd);
    if ('fehler' in r) return fail(400, { fehler: r.fehler, id });
    if (Object.keys(r.daten).length === 0) return fail(400, { fehler: 'Nichts geändert.', id });
    return schreiben(event, 'PUT', zielPfad(id), r.daten, 'Prüfung', id);
  },

  /** Datum zuruecknehmen: wieder „Termin folgt“, der Pruefungstag faellt aus dem Kalender. */
  zielTerminOffen: async (event) => {
    const fd = await event.request.formData();
    const id = String(fd.get('id') ?? '');
    if (!id) return fail(400, { fehler: 'Kennung fehlt.', id: '' });
    const r = terminZuruecknehmen(fd);
    if ('fehler' in r) return fail(400, { fehler: r.fehler, id });
    return schreiben(event, 'PUT', zielPfad(id), r.daten, 'Termin folgt', id);
  },

  /** Bestanden oder nicht bestanden schliesst das Ziel; zuruecknehmen oeffnet es wieder. */
  zielErgebnis: async (event) => {
    const fd = await event.request.formData();
    const id = String(fd.get('id') ?? '');
    const ergebnis = String(fd.get('ergebnis') ?? '');
    if (!id) return fail(400, { fehler: 'Kennung fehlt.', id: '' });
    const rumpf =
      ergebnis === 'offen'
        ? { erledigt: false }
        : ergebnis === 'bestanden' || ergebnis === 'nicht_bestanden'
          ? { ergebnis }
          : null;
    if (!rumpf) return fail(400, { fehler: 'Unbekanntes Ergebnis.', id });
    const text = ergebnis === 'offen' ? 'Wieder offen' : ergebnis === 'bestanden' ? 'Bestanden' : 'Nicht bestanden';
    return schreiben(event, 'PUT', zielPfad(id), rumpf, text, id);
  },

  zielLoeschen: async (event) => {
    const id = String((await event.request.formData()).get('id') ?? '');
    if (!id) return fail(400, { fehler: 'Kennung fehlt.', id: '' });
    return schreiben(event, 'DELETE', zielPfad(id), null, 'Gelöscht', id);
  },
};
