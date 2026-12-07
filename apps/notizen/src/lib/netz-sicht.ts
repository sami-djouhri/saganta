import { netzLayout, type Punkt } from './netz-layout';

export interface Kante {
  a: number;
  b: number;
  art: string;
}

/**
 * Alle Knoten höchstens `tiefe` Schritte von `start` entfernt, `start`
 * eingeschlossen. Kanten zum Notizbuch zählen nicht als Weg: über ein Buch
 * wäre jede Notiz des Buchs zwei Schritte entfernt, und die Umgebung wäre
 * das halbe Netz.
 */
export function umgebung(start: number, kanten: Kante[], tiefe: number): Set<number> {
  const nachbarn = new Map<number, number[]>();
  for (const k of kanten) {
    if (k.art === 'buch') continue;
    (nachbarn.get(k.a) ?? nachbarn.set(k.a, []).get(k.a)!).push(k.b);
    (nachbarn.get(k.b) ?? nachbarn.set(k.b, []).get(k.b)!).push(k.a);
  }
  const drin = new Set([start]);
  let rand = [start];
  for (let schritt = 0; schritt < tiefe && rand.length; schritt++) {
    const neu: number[] = [];
    for (const id of rand) {
      for (const n of nachbarn.get(id) ?? []) {
        if (!drin.has(n)) {
          drin.add(n);
          neu.push(n);
        }
      }
    }
    rand = neu;
  }
  return drin;
}

/** Kennungen fehlender Notizen liegen weit unter denen der Notizbücher (`-buchId`). */
export const GEIST_BASIS = -1_000_000;

/** Wie `verweisSchluessel`: Leerraum zusammengezogen, ohne Groß- und Kleinschreibung. */
const schluessel = (t: string) => t.split(/\s+/).filter(Boolean).join(' ').toLowerCase();

/**
 * Ein `[[Titel]]` ohne Notiz wird ein Knoten, so wie Obsidian eine Notiz
 * zeigt, die erst angelegt werden muss. Gleicher Titel in anderer Schreibung
 * ist derselbe Knoten. Die Kennungen folgen der Sortierung der Titel, nicht
 * der Reihenfolge der Notizen: so behält ein Geist seine Kennung, wenn eine
 * zweite Notiz auf ihn verweist.
 */
export function geister(offene: { von: number; titel: string }[]): {
  knoten: { id: number; titel: string; grad: number }[];
  kanten: Kante[];
} {
  const nachSchluessel = new Map<string, { titel: string; von: Set<number> }>();
  for (const o of offene) {
    const s = schluessel(o.titel);
    if (!s) continue;
    const eintrag = nachSchluessel.get(s) ?? { titel: o.titel.trim(), von: new Set<number>() };
    eintrag.von.add(o.von);
    nachSchluessel.set(s, eintrag);
  }
  const sortiert = [...nachSchluessel.entries()].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  const knoten: { id: number; titel: string; grad: number }[] = [];
  const kanten: Kante[] = [];
  sortiert.forEach(([, e], i) => {
    const id = GEIST_BASIS - i;
    knoten.push({ id, titel: e.titel, grad: e.von.size });
    for (const von of [...e.von].sort((x, y) => x - y)) kanten.push({ a: von, b: id, art: 'offen' });
  });
  return { knoten, kanten };
}

/** Zusammenhängende Gruppen, die größte zuerst; bei gleicher Größe die mit der kleinsten Position in `ids`. */
export function gruppen(ids: number[], kanten: { a: number; b: number }[]): number[][] {
  const index = new Map(ids.map((id, i) => [id, i]));
  const eltern = ids.map((_, i) => i);
  const wurzel = (i: number): number => {
    while (eltern[i] !== i) {
      eltern[i] = eltern[eltern[i]!]!;
      i = eltern[i]!;
    }
    return i;
  };
  for (const k of kanten) {
    const a = index.get(k.a);
    const b = index.get(k.b);
    if (a === undefined || b === undefined) continue;
    const ra = wurzel(a);
    const rb = wurzel(b);
    if (ra !== rb) eltern[Math.max(ra, rb)] = Math.min(ra, rb);
  }
  const nachWurzel = new Map<number, number[]>();
  ids.forEach((id, i) => {
    const w = wurzel(i);
    (nachWurzel.get(w) ?? nachWurzel.set(w, []).get(w)!).push(id);
  });
  return [...nachWurzel.entries()]
    .sort(([wa, a], [wb, b]) => b.length - a.length || wa - wb)
    .map(([, g]) => g);
}

/**
 * Jede Gruppe für sich anordnen und die Gruppen dann in Reihen nebeneinander
 * legen, die größte oben links. Vorher lag alles in einem Kräftemodell: kleine
 * Gruppen schoben sich zwischen die großen, und Einzelne bildeten einen Ring,
 * der das Netz beim Einpassen klein machte.
 *
 * Einzelne Notizen (Gruppen aus einem Knoten) kommen zuletzt in ein eigenes
 * Raster. `seitenverhaeltnis` ist Breite durch Höhe der Fläche: am Telefon
 * (hochkant) werden die Reihen schmaler, damit das Ganze die Fläche füllt.
 */
export function netzLayoutGetrennt(
  ids: number[],
  kanten: { a: number; b: number }[],
  optionen: { laenge?: number; seitenverhaeltnis?: number } = {},
): Map<number, Punkt> {
  const laenge = optionen.laenge ?? 70;
  const verhaeltnis = optionen.seitenverhaeltnis ?? 1.5;
  const aus = new Map<number, Punkt>();
  const alle = gruppen(ids, kanten);
  const mehrere = alle.filter((g) => g.length > 1);
  const einzelne = alle.filter((g) => g.length === 1).map((g) => g[0]!);

  // Rahmen je Gruppe in eigenen Koordinaten (Mitte bei 0).
  const kloetze: { lage: Map<number, Punkt>; b: number; h: number; x0: number; y0: number }[] = [];
  for (const g of mehrere) {
    const drin = new Set(g);
    const lage = netzLayout(g, kanten.filter((k) => drin.has(k.a) && drin.has(k.b)), { laenge });
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const p of lage.values()) {
      minX = Math.min(minX, p.x); maxX = Math.max(maxX, p.x);
      minY = Math.min(minY, p.y); maxY = Math.max(maxY, p.y);
    }
    kloetze.push({ lage, b: maxX - minX, h: maxY - minY, x0: minX, y0: minY });
  }
  if (einzelne.length) {
    const spalten = Math.max(1, Math.round(Math.sqrt(einzelne.length * verhaeltnis)));
    const lage = new Map<number, Punkt>();
    einzelne.forEach((id, i) => lage.set(id, { x: (i % spalten) * laenge, y: Math.floor(i / spalten) * laenge * 0.8 }));
    const zeilen = Math.ceil(einzelne.length / spalten);
    kloetze.push({ lage, b: (spalten - 1) * laenge, h: (zeilen - 1) * laenge * 0.8, x0: 0, y0: 0 });
  }

  // Reihen füllen bis zur Zielbreite: Fläche aller Klötze, auf das Verhältnis gebracht.
  const luecke = laenge * 1.2;
  const flaeche = kloetze.reduce((s, k) => s + (k.b + luecke) * (k.h + luecke), 0);
  const zielBreite = Math.max(...kloetze.map((k) => k.b + luecke), Math.sqrt(flaeche * verhaeltnis));
  let x = 0;
  let y = 0;
  let reihenHoehe = 0;
  for (const k of kloetze) {
    if (x > 0 && x + k.b > zielBreite) {
      x = 0;
      y += reihenHoehe + luecke;
      reihenHoehe = 0;
    }
    for (const [id, p] of k.lage) aus.set(id, { x: x + p.x - k.x0, y: y + p.y - k.y0 });
    x += k.b + luecke;
    reihenHoehe = Math.max(reihenHoehe, k.h);
  }
  return aus;
}

export interface Schild {
  id: number;
  /** Mitte oben der Beschriftung, in Bildschirmpixeln. */
  x: number;
  y: number;
  breite: number;
  hoehe: number;
  /** Ausweichstelle über dem Punkt, falls unten kein Platz ist. */
  yOben?: number;
  /** Höher gewinnt: gewählt, Umgebung, Treffer, dann Verbindungszahl. */
  rang: number;
}

/**
 * Welche Namen gezeichnet werden und wo (Kennung → obere Kante): der Reihe
 * nach vom höchsten Rang, jeder nur, wenn er keinen schon gesetzten berührt. Ein Name, der fehlt, erscheint beim
 * Hineinzoomen, statt dass zwei übereinander unlesbar werden. `hindernisse`
 * sind die Punkte selbst (Mitte oben wie bei einem Schild).
 */
export function freieSchilder(
  schilder: Schild[],
  abstand = 2,
  hindernisse: { x: number; y: number; breite: number; hoehe: number }[] = [],
): Map<number, number> {
  // Punkte der Knoten zählen wie schon gesetzte Namen: ein Name, der über
  // einem fremden Punkt läge, verdeckte ihn.
  const gesetzt: { x: number; y: number; breite: number; hoehe: number }[] = [...hindernisse];
  const aus = new Map<number, number>();
  const reihe = [...schilder].sort((a, b) => b.rang - a.rang || a.id - b.id);
  const frei = (s: Schild, y: number) => {
    const l = s.x - s.breite / 2;
    const r = s.x + s.breite / 2;
    return gesetzt.every((g) => {
      const gl = g.x - g.breite / 2;
      const gr = g.x + g.breite / 2;
      return r + abstand <= gl || gr + abstand <= l || y + s.hoehe + abstand <= g.y || g.y + g.hoehe + abstand <= y;
    });
  };
  for (const s of reihe) {
    // Erst unter dem Punkt, sonst darüber; passt beides nicht, bleibt er weg.
    const y = frei(s, s.y) ? s.y : s.yOben !== undefined && frei(s, s.yOben) ? s.yOben : null;
    if (y === null) continue;
    gesetzt.push({ ...s, y });
    aus.set(s.id, y);
  }
  return aus;
}

/**
 * Suchtreffer in fester Reihenfolge: Titel, die mit der Eingabe beginnen, vor
 * denen, die sie enthalten, dann nach Verbindungszahl. Enter springt der Reihe
 * nach durch diese Liste.
 */
export function suchTreffer(knoten: { id: number; titel: string; grad: number }[], suche: string): number[] {
  const s = schluessel(suche);
  if (!s) return [];
  return knoten
    .map((n) => ({ n, t: schluessel(n.titel) }))
    .filter(({ t }) => t.includes(s))
    .sort((a, b) => Number(b.t.startsWith(s)) - Number(a.t.startsWith(s)) || b.n.grad - a.n.grad || a.n.id - b.n.id)
    .map(({ n }) => n.id);
}

/** Wonach eingefärbt wird. Bei Schlagwort zählt das erste in alphabetischer Folge. */
export type Faerbung = 'buch' | 'tag';

export function ersterTag(tags: string[] | undefined): string | null {
  if (!tags?.length) return null;
  return [...tags].sort((a, b) => (a.toLowerCase() < b.toLowerCase() ? -1 : a.toLowerCase() > b.toLowerCase() ? 1 : 0))[0]!;
}
