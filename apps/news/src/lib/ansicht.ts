// Reine Logik der Hauptseite (ohne SvelteKit), damit sie testbar ist:
// Filter aus der Adresse lesen, Adressen bauen, Story-Zustand ableiten.
// Die Daten kommen seit Stufe 2 aus der Engine (`/api/leser/*`), nicht mehr
// aus saganta-news-api.

export type Ansicht = 'stories' | 'artikel';

export interface Filter {
  ansicht: Ansicht;
  thema: string;
  gemerkt: boolean;
  ungelesen: boolean;
}

export interface LeserArtikel {
  id: number;
  titel: string;
  quelle: string;
  url: string;
  kurztext: string | null;
  erschienen: string | null;
  story_id: number | null;
  themen: string[];
  wohnort: string | null;
  rang: number;
  warum: string[];
  gelesen: boolean;
  gemerkt: boolean;
  daumen: number;
}

export interface LeserStory {
  story_id: number | null;
  titel: string;
  kurztext: string | null;
  themen: string[];
  wohnort: string | null;
  quellen_zahl: number;
  rang: number;
  warum: string[];
  gelesen: boolean;
  artikel: LeserArtikel[];
}

export interface LeserProfil {
  themen: Record<string, { app: boolean; briefing: boolean }>;
  themen_namen: Record<string, string>;
}

/** Filter aus den Suchparametern. „Gemerkt“ gibt es nur je Artikel, deshalb
 *  schaltet es die Ansicht auf Artikel. Ein unbekanntes Thema fällt weg, statt
 *  die Engine mit 422 antworten zu lassen. */
export function filterAus(params: URLSearchParams, themen: readonly string[]): Filter {
  const gemerkt = params.get('gemerkt') === '1';
  const thema = params.get('thema') ?? '';
  return {
    ansicht: gemerkt || params.get('ansicht') === 'artikel' ? 'artikel' : 'stories',
    thema: themen.includes(thema) ? thema : '',
    gemerkt,
    ungelesen: params.get('ungelesen') === '1',
  };
}

/** Adresse der Hauptseite; Vorgaben (Stories, alle Themen) bleiben weg. */
export function adresse(f: Filter, aenderung: Partial<Filter> = {}): string {
  const n = { ...f, ...aenderung };
  const p = new URLSearchParams();
  if (n.gemerkt) p.set('gemerkt', '1');
  else if (n.ansicht === 'artikel') p.set('ansicht', 'artikel');
  if (n.thema) p.set('thema', n.thema);
  if (n.ungelesen) p.set('ungelesen', '1');
  const qs = p.toString();
  return qs ? `/?${qs}` : '/';
}

/** Abfrage an die Engine für diesen Filter. */
export function engineAbfrage(f: Filter): string {
  const p = new URLSearchParams();
  if (f.thema) p.set('thema', f.thema);
  if (f.ungelesen) p.set('nur_ungelesen', 'true');
  if (f.ansicht === 'artikel') {
    if (f.gemerkt) p.set('nur_gemerkt', 'true');
    p.set('limit', '60');
  } else {
    p.set('limit', '40');
  }
  return `/api/leser/${f.ansicht}?${p.toString()}`;
}

/** Reiter: Themen, die das Konto in der App sehen will, in der Reihenfolge der
 *  Engine. Das gerade gewählte bleibt sichtbar, auch wenn es abgeschaltet ist. */
export function reiter(profil: LeserProfil | null, gewaehlt: string): { id: string; name: string }[] {
  if (!profil) return [];
  return Object.entries(profil.themen_namen)
    .filter(([id]) => profil.themen[id]?.app || id === gewaehlt)
    .map(([id, name]) => ({ id, name }));
}

/** Zustand einer Story-Karte aus ihren Artikeln: gemerkt, sobald einer gemerkt
 *  ist; Daumen ist der erste gesetzte (die Engine setzt ihn nur an einem). */
export function storyZustand(s: LeserStory): { gemerkt: boolean; daumen: number } {
  return {
    gemerkt: s.artikel.some((a) => a.gemerkt),
    daumen: s.artikel.find((a) => a.daumen !== 0)?.daumen ?? 0,
  };
}

/** Wohin eine Aktion an einer Story-Karte geht: Stories ohne `story_id` sind
 *  Einzelartikel, dort gilt der Artikel-Endpunkt. */
export function zustandsZiel(s: LeserStory): { art: 'stories' | 'artikel'; id: number } | null {
  if (s.story_id !== null) return { art: 'stories', id: s.story_id };
  const a = s.artikel[0];
  return a ? { art: 'artikel', id: a.id } : null;
}
