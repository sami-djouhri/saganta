// Reine Logik der Seiten Einstellungen und Quellen (ohne SvelteKit), damit sie
// testbar ist: Formular in den Rumpf für die Engine übersetzen, gelernte
// Gewichte lesbar machen, Quellen ordnen.

import type { LeserProfil } from './ansicht';

/** Tagestypen, wie Home Assistant sie an die Engine gibt (Kalender `frei`
 *  heißt dort `Wochenende`). Reihenfolge = Anzeige. */
export const TAGESTYPEN = [
  { id: 'Arbeit', name: 'Arbeitstag' },
  { id: 'Schule', name: 'Schultag' },
  { id: 'Urlaub', name: 'Urlaub' },
  { id: 'Feiertag', name: 'Feiertag' },
  { id: 'Wochenende', name: 'Frei und Wochenende' },
] as const;

export interface ProfilVoll extends LeserProfil {
  gewichte: Record<string, number>;
  im_haushalt: boolean;
  briefing_minuten: number;
  briefing_zeiten: Record<string, string>;
}

export interface ProfilPatch {
  themen: Record<string, { app: boolean; briefing: boolean }>;
  im_haushalt: boolean;
  briefing_minuten: number;
  briefing_zeiten: Record<string, string | null>;
}

type Formular = { get(name: string): FormDataEntryValue | null };

const UHRZEIT = /^([01]\d|2[0-3]):[0-5]\d$/;

/** Formular der Einstellungsseite als PATCH-Rumpf. Kästchen fehlen im
 *  Formular, wenn sie aus sind; deshalb werden alle bekannten Themen und
 *  Tagestypen ausdrücklich gesetzt, sonst ließe sich nichts abschalten.
 *  Fehler kommen als Text zurück, damit die Seite sie zeigen kann. */
export function profilPatchAus(
  form: Formular,
  themenIds: readonly string[],
): { patch: ProfilPatch } | { fehler: string } {
  const themen: ProfilPatch['themen'] = {};
  for (const id of themenIds) {
    themen[id] = { app: form.get(`app:${id}`) === 'on', briefing: form.get(`briefing:${id}`) === 'on' };
  }
  const minuten = Number(String(form.get('briefing_minuten') ?? '').trim());
  if (!Number.isInteger(minuten) || minuten < 1 || minuten > 15) {
    return { fehler: 'Länge des Briefings: ganze Minuten von 1 bis 15.' };
  }
  const zeiten: ProfilPatch['briefing_zeiten'] = {};
  for (const t of TAGESTYPEN) {
    const wert = String(form.get(`zeit:${t.id}`) ?? '').trim();
    if (wert && !UHRZEIT.test(wert)) return { fehler: `Uhrzeit für ${t.name}: HH:MM erwartet.` };
    zeiten[t.id] = wert || null;
  }
  return {
    patch: {
      themen,
      im_haushalt: form.get('im_haushalt') === 'on',
      briefing_minuten: minuten,
      briefing_zeiten: zeiten,
    },
  };
}

export interface Gewicht {
  art: 'thema' | 'quelle';
  name: string;
  wert: number;
}

/** Gelernte Gewichte (`thema:politik`, `quelle:heise`) für die Anzeige, die
 *  stärksten zuerst. Nullwerte fallen weg: sie ändern am Rang nichts. */
export function gewichteListe(gewichte: Record<string, number>, themenNamen: Record<string, string>): Gewicht[] {
  const out: Gewicht[] = [];
  for (const [schluessel, wert] of Object.entries(gewichte)) {
    if (!wert) continue;
    const i = schluessel.indexOf(':');
    const art = schluessel.slice(0, i);
    const name = schluessel.slice(i + 1);
    if (art === 'thema') out.push({ art, name: themenNamen[name] ?? name, wert });
    else if (art === 'quelle' && name) out.push({ art, name, wert });
  }
  return out.sort((a, b) => Math.abs(b.wert) - Math.abs(a.wert) || a.name.localeCompare(b.name, 'de'));
}

// ── Quellen ───────────────────────────────────────────────────────────

export interface Quelle {
  id: number;
  name: string;
  url: string;
  feed_type: string;
  category: string | null;
  weight: number;
  is_local: boolean;
  is_active: boolean;
  max_age_hours: number | null;
  article_count: number;
  latest_fetched_at: string | null;
  days_since_latest: number | null;
  status: 'ok' | 'empty' | 'stale' | 'inactive' | string;
}

export const STATUS_TEXT: Record<string, string> = {
  ok: 'liefert',
  stale: 'liefert nichts mehr',
  empty: 'noch nie geliefert',
  inactive: 'abgeschaltet',
};

/** Erst was Aufmerksamkeit braucht (verstummt, leer), dann die laufenden,
 *  abgeschaltete zuletzt; innerhalb nach Name. */
export function quellenOrdnen(quellen: readonly Quelle[]): Quelle[] {
  const rang: Record<string, number> = { stale: 0, empty: 1, ok: 2, inactive: 3 };
  return [...quellen].sort(
    (a, b) => (rang[a.status] ?? 2) - (rang[b.status] ?? 2) || a.name.localeCompare(b.name, 'de'),
  );
}

/** Kategorien, die schon vergeben sind, als Vorschlagsliste beim Anlegen. Die
 *  Engine leitet die Themen daraus ab; eine neu erfundene trifft kein Thema. */
export function kategorien(quellen: readonly Quelle[]): string[] {
  return [...new Set(quellen.map((q) => q.category).filter((k): k is string => !!k))].sort();
}

const FEED_TYPEN = ['rss', 'youtube', 'mastodon'] as const;

/** Formular „Quelle anlegen“ als POST-Rumpf. Nur RSS, YouTube und Mastodon:
 *  die übrigen Arten (hn, newsletter, marktwatch) haben eigene Abholer. */
export function neueQuelleAus(form: Formular): { rumpf: Record<string, unknown> } | { fehler: string } {
  const name = String(form.get('name') ?? '').trim();
  const url = String(form.get('url') ?? '').trim();
  const feedType = String(form.get('feed_type') ?? 'rss');
  const kategorie = String(form.get('category') ?? '').trim();
  const gewicht = Number(form.get('weight') ?? 5);
  if (!name || name.length > 200) return { fehler: 'Name fehlt oder ist zu lang.' };
  if (!/^https?:\/\/\S+$/.test(url)) return { fehler: 'Adresse muss mit http:// oder https:// beginnen.' };
  if (!(FEED_TYPEN as readonly string[]).includes(feedType)) return { fehler: 'Unbekannte Art.' };
  if (!Number.isInteger(gewicht) || gewicht < 1 || gewicht > 10) return { fehler: 'Gewicht 1 bis 10.' };
  return {
    rumpf: {
      name,
      url,
      feed_type: feedType,
      category: kategorie || null,
      weight: gewicht,
      is_local: form.get('is_local') === 'on',
      is_active: true,
    },
  };
}

/** Änderung an einer Quelle. Name und Adresse bleiben bewusst draußen: die
 *  Artikel hängen am Namen, und Herb, Gartiko und der PARTEI-Bot filtern
 *  danach; eine Umbenennung trennte den Bestand still von der Quelle. */
export function quelleAenderungAus(form: Formular): { id: number; rumpf: Record<string, unknown> } | { fehler: string } {
  const id = Number(form.get('id'));
  if (!Number.isInteger(id) || id < 1) return { fehler: 'Ungültige Quelle.' };
  const rumpf: Record<string, unknown> = {};
  const aktiv = form.get('is_active');
  if (aktiv === 'true' || aktiv === 'false') rumpf.is_active = aktiv === 'true';
  const gewicht = form.get('weight');
  if (gewicht !== null) {
    const g = Number(gewicht);
    if (!Number.isInteger(g) || g < 1 || g > 10) return { fehler: 'Gewicht 1 bis 10.' };
    rumpf.weight = g;
  }
  if (!Object.keys(rumpf).length) return { fehler: 'Nichts zu ändern.' };
  return { id, rumpf };
}
