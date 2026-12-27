import type { Liste } from './aufgaben-bff';
import { datumsEtikett, dauer, tagePlus } from './ordnen';

export interface Erkannt {
  titel: string;
  /** ISO-Datum der Frist. */
  faellig: string | null;
  /** `HH:mm`; gesetzt nur zusammen mit `faellig`. */
  uhrzeit: string | null;
  prioritaet: string | null;
  projekt: string | null;
  listeId: string | null;
  dauerMin: number | null;
  /** Fuer die Zeile ueber dem Feld, in der Reihenfolge des Erkennens. */
  etiketten: string[];
}

const WOCHENTAGE: Record<string, number> = {
  montag: 1, dienstag: 2, mittwoch: 3, donnerstag: 4, freitag: 5, samstag: 6, sonntag: 7,
};
const DATUM = /^(\d{1,2})\.(\d{1,2})\.(\d{2}|\d{4})?$/;
const UHR_ZUSAMMEN = /^(\d{1,2})(?:[:.](\d{2}))?uhr$/;
const UHR_ZAHL = /^(\d{1,2})(?:[:.](\d{2}))?$/;
const UHR_DOPPELPUNKT = /^(\d{1,2}):(\d{2})$/;
const DAUER_ZUSAMMEN = /^(\d+(?:[.,]\d+)?)(min|h|std)$/;
const DAUER_ZAHL = /^\d+(?:[.,]\d+)?$/;
const DAUER_EINHEIT: Record<string, number> = { min: 1, minuten: 1, h: 60, std: 60, stunde: 60, stunden: 60 };
const PRIO: Record<string, string> = {
  '!hoch': 'hoch', '!h': 'hoch', '!!': 'hoch', '!mittel': 'mittel', '!niedrig': 'niedrig', '!n': 'niedrig',
};
const PRIO_NAME: Record<string, string> = { hoch: 'Hoch', mittel: 'Mittel', niedrig: 'Niedrig' };

/** Satzzeichen am Wortende zaehlen nicht mit („morgen," ist morgen). */
function kern(wort: string): string {
  return wort.replace(/[,;!?]+$/, '').toLowerCase().replace(/ü/g, 'ue').replace(/ä/g, 'ae').replace(/ö/g, 'oe');
}

function ohneZeichen(s: string): string {
  return s.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
}

/** Wochentag 1 (Montag) bis 7 (Sonntag) eines ISO-Datums. */
function wochentag(datum: string): number {
  const [j, m, t] = datum.split('-').map(Number);
  const d = new Date(Date.UTC(j!, m! - 1, t!)).getUTCDay();
  return d === 0 ? 7 : d;
}

function gueltigesDatum(j: number, m: number, t: number): string | null {
  const d = new Date(Date.UTC(j, m - 1, t));
  if (d.getUTCFullYear() !== j || d.getUTCMonth() !== m - 1 || d.getUTCDate() !== t) return null;
  return `${String(j).padStart(4, '0')}-${String(m).padStart(2, '0')}-${String(t).padStart(2, '0')}`;
}

function zeit(m: RegExpMatchArray): string | null {
  const h = Number(m[1]);
  const min = m[2] ? Number(m[2]) : 0;
  if (!(h >= 0 && h <= 23 && min >= 0 && min <= 59)) return null;
  return `${String(h).padStart(2, '0')}:${String(min).padStart(2, '0')}`;
}

function minuten(zahl: string, faktor: number): number | null {
  const wert = Number(zahl.replace(',', '.'));
  if (!Number.isFinite(wert)) return null;
  const m = Math.round(wert * faktor);
  return m >= 1 && m <= 1440 ? m : null;
}

/**
 * @param heute ISO-Datum
 * @param jetzt `HH:mm`; eine Uhrzeit ohne Tag, die heute schon vorbei ist, gilt morgen.
 * @param projekte Slug auf Name
 */
export function schnelleingabe(
  text: string,
  heute: string,
  jetzt: string,
  projekte: Record<string, string> = {},
  listen: Pick<Liste, 'id' | 'name'>[] = [],
): Erkannt {
  const woerter = text.trim().split(/\s+/).filter(Boolean);
  const weg = woerter.map(() => false);
  let datum: string | null = null;
  let uhr: string | null = null;
  let prio: string | null = null;
  let projekt: string | null = null;
  let liste: Pick<Liste, 'id' | 'name'> | null = null;
  let dauerMin: number | null = null;

  const k = (i: number): string | undefined => (woerter[i] === undefined ? undefined : kern(woerter[i]!));
  const nimm = (...i: number[]) => i.forEach((j) => (weg[j] = true));
  /** Ein „am“ oder „bis“ davor gehoert zum Datum. */
  const mitVorwort = (i: number) => {
    if (i > 0 && !weg[i - 1] && (k(i - 1) === 'am' || k(i - 1) === 'bis')) weg[i - 1] = true;
  };
  const setzeDatum = (d: string, i: number[]) => {
    if (datum !== null) return;
    datum = d;
    nimm(...i);
    mitVorwort(i[0]!);
  };
  /** „um 9uhr“: das „um“ davor gehoert dazu. */
  const mitUm = (i: number) => {
    if (i > 0 && !weg[i - 1] && woerter[i - 1]!.toLowerCase() === 'um') weg[i - 1] = true;
  };

  for (let i = 0; i < woerter.length; i++) {
    if (weg[i]) continue;
    const w = k(i)!;
    const roh = woerter[i]!;
    const ohneSatz = roh.replace(/[,;]+$/, '');
    let m: RegExpMatchArray | null;
    if (w === 'heute') setzeDatum(heute, [i]);
    else if (w === 'morgen') setzeDatum(tagePlus(heute, 1), [i]);
    else if (w === 'uebermorgen') setzeDatum(tagePlus(heute, 2), [i]);
    else if (w in WOCHENTAGE) {
      const abstand = (WOCHENTAGE[w]! - wochentag(heute) + 7) % 7;
      setzeDatum(tagePlus(heute, abstand), [i]);
    } else if ((w === 'naechste' || w === 'naechster') && k(i + 1) === 'woche') {
      setzeDatum(tagePlus(heute, 8 - wochentag(heute)), [i, i + 1]);
    } else if (w === 'in' && /^\d+$/.test(k(i + 1) ?? '') && ['tag', 'tagen', 'woche', 'wochen'].includes(k(i + 2) ?? '')) {
      const n = Math.min(Number(k(i + 1)), 730);
      setzeDatum(tagePlus(heute, k(i + 2)!.startsWith('woche') ? n * 7 : n), [i, i + 1, i + 2]);
    } else if (datum === null && (m = ohneSatz.match(DATUM))) {
      const jahrText = m[3] ?? '';
      const heuteJahr = Number(heute.slice(0, 4));
      const jahr = jahrText.length === 0 ? heuteJahr : jahrText.length === 2 ? 2000 + Number(jahrText) : Number(jahrText);
      let d = gueltigesDatum(jahr, Number(m[2]), Number(m[1]));
      // Ohne Jahr und schon vorbei: das naechste Mal.
      if (d && !jahrText && d < heute) d = gueltigesDatum(jahr + 1, Number(m[2]), Number(m[1]));
      if (d) setzeDatum(d, [i]);
    } else if (uhr === null && (m = w.match(UHR_ZUSAMMEN))) {
      const z = zeit(m);
      if (z) { uhr = z; nimm(i); mitUm(i); }
    } else if (uhr === null && (m = w.match(UHR_ZAHL)) && k(i + 1) === 'uhr') {
      const z = zeit(m);
      if (z) { uhr = z; nimm(i, i + 1); mitUm(i); }
    } else if (uhr === null && w === 'um' && (m = (k(i + 1) ?? '').match(UHR_ZAHL))) {
      const z = zeit(m);
      if (z) {
        uhr = z;
        nimm(i, i + 1);
        if (k(i + 2) === 'uhr') nimm(i + 2);
      }
    } else if (uhr === null && (m = w.match(UHR_DOPPELPUNKT))) {
      const z = zeit(m);
      if (z) { uhr = z; nimm(i); }
    } else if (prio === null && roh.toLowerCase() in PRIO) {
      prio = PRIO[roh.toLowerCase()]!;
      nimm(i);
    } else if (dauerMin === null && (m = w.match(DAUER_ZUSAMMEN))) {
      const d = minuten(m[1]!, DAUER_EINHEIT[m[2]!]!);
      if (d) { dauerMin = d; nimm(i); }
    } else if (dauerMin === null && DAUER_ZAHL.test(w) && (k(i + 1) ?? '') in DAUER_EINHEIT) {
      const d = minuten(w, DAUER_EINHEIT[k(i + 1)!]!);
      if (d) { dauerMin = d; nimm(i, i + 1); }
    } else if (roh.startsWith('#') && roh.length > 1 && projekt === null && liste === null) {
      const suche = ohneZeichen(roh.slice(1));
      const l = listen.find((x) => ohneZeichen(x.name) === suche);
      const p = Object.entries(projekte).find(([slug, name]) => ohneZeichen(slug) === suche || ohneZeichen(name) === suche);
      if (l) { liste = l; nimm(i); } else if (p) { projekt = p[0]; nimm(i); }
    }
  }

  const titel = woerter.filter((_, j) => !weg[j]).join(' ').trim();
  const leer: Erkannt = {
    titel: text.trim(), faellig: null, uhrzeit: null, prioritaet: null, projekt: null, listeId: null, dauerMin: null, etiketten: [],
  };
  // Nur Kuerzel und kein Titel: dann ist die Zeile selbst gemeint („Morgen“ als Aufgabe).
  if (!titel) return leer;

  if (uhr !== null && datum === null) datum = uhr > jetzt ? heute : tagePlus(heute, 1);
  const etiketten: string[] = [];
  if (datum !== null) {
    const e = datumsEtikett(datum, heute);
    etiketten.push('fällig ' + (e === 'Heute' || e === 'Morgen' ? e.toLowerCase() : e));
  }
  if (uhr !== null) etiketten.push(`um ${uhr}`);
  if (dauerMin !== null) etiketten.push(dauer(dauerMin));
  if (prio !== null) etiketten.push(PRIO_NAME[prio] ?? prio);
  if (liste !== null) etiketten.push((liste as Pick<Liste, 'id' | 'name'>).name);
  if (projekt !== null) etiketten.push(projekte[projekt] ?? projekt);

  return {
    titel: titel.slice(0, 500),
    faellig: datum,
    uhrzeit: uhr,
    prioritaet: prio,
    projekt,
    listeId: liste ? (liste as Pick<Liste, 'id' | 'name'>).id : null,
    dauerMin,
    etiketten,
  };
}

/** Startzeit als Berliner Wanduhrzeit ohne Zone, wie der Dienst sie haelt. */
export function startAus(datum: string, uhrzeit: string): string {
  return `${datum}T${uhrzeit}:00`;
}

/** Ende nach der Dauer, ohne Dauer eine halbe Stunde (der Kalender zeigt sonst einen Strich). */
export function endeAus(start: string, dauerMin: number | null): string {
  const [d, z] = start.split('T');
  const [h, m] = z!.split(':').map(Number);
  const gesamt = h! * 60 + m! + (dauerMin ?? 30);
  const tag = tagePlus(d!, Math.floor(gesamt / 1440));
  const rest = gesamt % 1440;
  return `${tag}T${String(Math.floor(rest / 60)).padStart(2, '0')}:${String(rest % 60).padStart(2, '0')}:00`;
}
