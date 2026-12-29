import { KALENDER_BFF_BASE_URL } from '$app/env/private';
import { fail, type RequestEvent } from '@sveltejs/kit';
import { backendSecret, kalenderBffFetch, kalenderBffToken } from '#lib/kalender-bff.ts';
import type { Gewohnheit } from '#lib/gewohnheit.ts';
import { wahlLesen, type GeseheneQuelle } from '#lib/quellen.ts';

const KATEGORIEN = ['lernen', 'lesen', 'sport', 'hobby', 'sonstige'] as const;
/** Leer = egal; gleiches Muster wie Dienst und kalender-bff. */
const WUNSCHZEITEN = ['', 'morgens', 'mittags', 'nachmittags', 'abends'] as const;
const ANSTRENGUNGEN = ['', 'leicht', 'mittel', 'anstrengend'] as const;

const UHR = /^([01]\d|2[0-3]):[0-5]\d$/;
const FARBE = /^#[0-9a-fA-F]{6}$/;

export function ctx(locals: App.Locals): { base: string; token: string } | null {
  if (!locals.user || !KALENDER_BFF_BASE_URL) return null;
  return { base: KALENDER_BFF_BASE_URL, token: kalenderBffToken(locals.user, backendSecret()) };
}

/** Die Meldung des nativen Dienstes statt der ganzen Fehlerkette (wie in `konten`). */
export function fehlerText(err: unknown): string {
  let rest = String(err);
  for (let i = 0; i < 3; i++) {
    const anfang = rest.indexOf('{');
    if (anfang < 0) break;
    try {
      const detail = JSON.parse(rest.slice(anfang)).detail;
      if (typeof detail !== 'string') break;
      rest = detail.replace(/^kalender error:\s*/, '');
      if (!rest.startsWith('{')) return rest;
    } catch {
      break;
    }
  }
  return 'Das hat nicht geklappt.';
}

export function zahl(fd: FormData, feld: string): number {
  return Number(String(fd.get(feld) ?? '').trim().replace(',', '.'));
}

/**
 * Formular zu Rumpf. `active` und `learning_mode` gehen immer mit: ein nicht
 * angehakter Kasten fehlt im Formular ganz, und ein fehlendes Feld liesse der
 * Dienst unveraendert. So liesse sich der Lernmodus nie wieder abschalten.
 */
export function rumpf(fd: FormData): { daten: Record<string, unknown> } | { fehler: string } {
  const name = String(fd.get('name') ?? '').trim();
  if (!name) return { fehler: 'Name fehlt.' };
  const color = String(fd.get('color') ?? '#4a9eff');
  if (!FARBE.test(color)) return { fehler: 'Farbe ungültig.' };
  const category = String(fd.get('category') ?? 'sonstige');
  if (!(KATEGORIEN as readonly string[]).includes(category)) return { fehler: 'Unbekannte Art.' };
  const ziel = zahl(fd, 'target_hours_per_week');
  if (!(ziel > 0 && ziel <= 80)) return { fehler: 'Wochenziel zwischen 0 und 80 Stunden.' };
  const dauer = Math.round(zahl(fd, 'session_duration_minutes'));
  if (!(dauer >= 15 && dauer <= 480)) return { fehler: 'Sitzung zwischen 15 und 480 Minuten.' };

  const zeiten = {
    weekday_start: String(fd.get('weekday_start') ?? ''),
    weekday_end: String(fd.get('weekday_end') ?? ''),
    weekend_start: String(fd.get('weekend_start') ?? ''),
    weekend_end: String(fd.get('weekend_end') ?? ''),
  };
  if (!Object.values(zeiten).every((w) => UHR.test(w))) return { fehler: 'Uhrzeit fehlt.' };
  // HH:MM vergleicht sich als Text richtig.
  if (zeiten.weekday_end <= zeiten.weekday_start) return { fehler: 'Werktags endet das Fenster vor dem Anfang.' };
  if (zeiten.weekend_end <= zeiten.weekend_start) return { fehler: 'Am Wochenende endet das Fenster vor dem Anfang.' };

  // Immer mitschicken, leer heisst „egal": ein fehlendes Feld liesse der Dienst stehen.
  const wunschzeit = String(fd.get('wunschzeit') ?? '');
  if (!(WUNSCHZEITEN as readonly string[]).includes(wunschzeit)) return { fehler: 'Unbekannte Wunschzeit.' };
  // Ebenso: leer heisst „automatisch", dann belegt der Dienst aus Art und Kategorie vor.
  const anstrengung = String(fd.get('anstrengung') ?? '');
  if (!(ANSTRENGUNGEN as readonly string[]).includes(anstrengung)) return { fehler: 'Unbekannte Anstrengung.' };

  const lernmodus = fd.get('learning_mode') === 'on';
  const daten: Record<string, unknown> = {
    name,
    color,
    category,
    target_hours_per_week: ziel,
    session_duration_minutes: dauer,
    ...zeiten,
    wunschzeit,
    anstrengung,
    learning_mode: lernmodus,
    // Immer mitschicken: ein fehlendes Feld liesse der Dienst stehen.
    nur_zuhause: fd.get('nur_zuhause') === 'on',
  };
  if (lernmodus) {
    const fokus = Math.round(zahl(fd, 'focus_block_minutes'));
    const pause = Math.round(zahl(fd, 'break_minutes'));
    if (!(fokus >= 5 && fokus <= 120)) return { fehler: 'Fokusblock zwischen 5 und 120 Minuten.' };
    if (!(pause >= 1 && pause <= 30)) return { fehler: 'Pause zwischen 1 und 30 Minuten.' };
    daten.focus_block_minutes = fokus;
    daten.break_minutes = pause;
  }
  return { daten };
}

export async function gewohnheitenLaden(
  c: { base: string; token: string },
  fetcher: typeof fetch,
): Promise<{ gewohnheiten: Gewohnheit[]; quellen: GeseheneQuelle[] | null; fehler: string | null }> {
  let gewohnheiten: Gewohnheit[] = [];
  let fehler: string | null = null;
  // Messquellen nur als Zugabe: scheitern sie, bleibt die Liste nutzbar, und
  // `null` blendet den Abschnitt aus (ein leeres Ergebnis hiesse „keine Quellen“).
  const quellenAbruf = kalenderBffFetch<GeseheneQuelle[]>(c.base, '/api/habits/quellen/gesehen?tage=60', c.token, fetcher)
    .catch(() => null);
  try {
    gewohnheiten = await kalenderBffFetch<Gewohnheit[]>(c.base, '/api/habits', c.token, fetcher);
  } catch (err) {
    fehler = fehlerText(err);
  }
  const quellen = await quellenAbruf;
  // Aktive zuerst, dann nach Name: pausierte stehen unten und stoeren nicht.
  gewohnheiten.sort((a, b) => Number(b.active) - Number(a.active) || a.name.localeCompare(b.name, 'de'));
  return { gewohnheiten, quellen: Array.isArray(quellen) ? quellen : null, fehler };
}

export const gewohnheitAktionen = {
  anlegen: async ({ locals, fetch, request }: RequestEvent) => {
    const c = ctx(locals);
    if (!c) return fail(401, { fehler: 'nicht angemeldet', id: '' });
    const r = rumpf(await request.formData());
    if ('fehler' in r) return fail(400, { fehler: r.fehler, id: 'neu' });
    try {
      await kalenderBffFetch(c.base, '/api/habits', c.token, fetch, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(r.daten),
      });
    } catch (err) {
      return fail(400, { fehler: fehlerText(err), id: 'neu' });
    }
    return { gespeichert: String(r.daten.name), id: '' };
  },

  aendern: async ({ locals, fetch, request }: RequestEvent) => {
    const c = ctx(locals);
    if (!c) return fail(401, { fehler: 'nicht angemeldet', id: '' });
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '');
    if (!id) return fail(400, { fehler: 'Kennung fehlt.', id: '' });
    const r = rumpf(fd);
    if ('fehler' in r) return fail(400, { fehler: r.fehler, id });
    try {
      await kalenderBffFetch(c.base, `/api/habits/${encodeURIComponent(id)}`, c.token, fetch, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(r.daten),
      });
    } catch (err) {
      return fail(400, { fehler: fehlerText(err), id });
    }
    return { gespeichert: String(r.daten.name), id: '' };
  },

  pausieren: async ({ locals, fetch, request }: RequestEvent) => {
    const c = ctx(locals);
    if (!c) return fail(401, { fehler: 'nicht angemeldet', id: '' });
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '');
    if (!id) return fail(400, { fehler: 'Kennung fehlt.', id: '' });
    const aktiv = fd.get('aktiv') === '1';
    try {
      await kalenderBffFetch(c.base, `/api/habits/${encodeURIComponent(id)}`, c.token, fetch, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ active: aktiv }),
      });
    } catch (err) {
      return fail(400, { fehler: fehlerText(err), id });
    }
    return { gespeichert: aktiv ? 'Fortgesetzt' : 'Pausiert', id: '' };
  },

  quelleHaengen: async ({ locals, fetch, request }: RequestEvent) => {
    const c = ctx(locals);
    if (!c) return fail(401, { fehler: 'nicht angemeldet', id: '' });
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '');
    const wahl = wahlLesen(String(fd.get('quelle') ?? ''));
    if (!id) return fail(400, { fehler: 'Kennung fehlt.', id: '' });
    if (!wahl) return fail(400, { fehler: 'Keine Quelle gewählt.', id });
    try {
      await kalenderBffFetch(c.base, `/api/habits/${encodeURIComponent(id)}/quellen`, c.token, fetch, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(wahl),
      });
    } catch (err) {
      return fail(400, { fehler: fehlerText(err), id });
    }
    return { gespeichert: 'Quelle verknüpft', id };
  },

  quelleLoesen: async ({ locals, fetch, request }: RequestEvent) => {
    const c = ctx(locals);
    if (!c) return fail(401, { fehler: 'nicht angemeldet', id: '' });
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '');
    const quelle = String(fd.get('quelle_id') ?? '');
    if (!id || !quelle) return fail(400, { fehler: 'Kennung fehlt.', id });
    try {
      await kalenderBffFetch(
        c.base,
        `/api/habits/${encodeURIComponent(id)}/quellen/${encodeURIComponent(quelle)}`,
        c.token,
        fetch,
        { method: 'DELETE' },
      );
    } catch (err) {
      return fail(400, { fehler: fehlerText(err), id });
    }
    return { gespeichert: 'Quelle gelöst', id };
  },

  loeschen: async ({ locals, fetch, request }: RequestEvent) => {
    const c = ctx(locals);
    if (!c) return fail(401, { fehler: 'nicht angemeldet', id: '' });
    const id = String((await request.formData()).get('id') ?? '');
    if (!id) return fail(400, { fehler: 'Kennung fehlt.', id: '' });
    try {
      await kalenderBffFetch(c.base, `/api/habits/${encodeURIComponent(id)}`, c.token, fetch, {
        method: 'DELETE',
      });
    } catch (err) {
      return fail(400, { fehler: fehlerText(err), id });
    }
    return { gespeichert: 'Gelöscht', id: '' };
  },
};
