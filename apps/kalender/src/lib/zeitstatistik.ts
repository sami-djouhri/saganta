export interface Taetigkeit {
  name: string;
  minuten: number;
  vorwoche_minuten: number;
}

export interface Art {
  art: string;
  name: string;
  minuten: number;
  vorwoche_minuten: number;
  taetigkeiten: Taetigkeit[];
}

export interface ZielZeile {
  habit_id: string;
  name: string;
  farbe: string | null;
  art: string;
  ziel_minuten: number;
  geplant_minuten: number;
  liegen_geblieben_minuten: number;
  getan_minuten: number;
  vorwoche_getan_minuten: number;
}

export interface Statistik {
  woche: string;
  von: string;
  bis: string;
  vorwoche: string;
  minuten: number;
  vorwoche_minuten: number;
  arten: Art[];
  ziele: ZielZeile[];
}

const WOCHE = /^(\d{4})-W(\d{2})$/;

/** Montag der ISO-Woche als lokales Datum. */
function montag(woche: string): Date | null {
  const t = WOCHE.exec(woche);
  if (!t) return null;
  const jan4 = new Date(Number(t[1]), 0, 4);
  const mo = new Date(jan4);
  mo.setDate(jan4.getDate() - ((jan4.getDay() + 6) % 7) + (Number(t[2]) - 1) * 7);
  return mo;
}

/** ISO-Woche eines Datums, „2027-W10“. */
export function isoWoche(d: Date): string {
  const t = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  t.setDate(t.getDate() + 3 - ((t.getDay() + 6) % 7));
  const jan4 = new Date(t.getFullYear(), 0, 4);
  const nr = 1 + Math.round(((t.getTime() - jan4.getTime()) / 86_400_000 - 3 + ((jan4.getDay() + 6) % 7)) / 7);
  return `${t.getFullYear()}-W${String(nr).padStart(2, '0')}`;
}

/** Nur gueltige Wochen weiterreichen, sonst die laufende. */
export function wocheAusAdresse(roh: string | null, heute: Date = new Date()): string {
  return roh && montag(roh) ? roh : isoWoche(heute);
}

/** Eine Woche vor oder zurueck. */
export function wocheVersetzt(woche: string, schritte: number): string {
  const mo = montag(woche);
  if (!mo) return woche;
  mo.setDate(mo.getDate() + schritte * 7);
  return isoWoche(mo);
}

/** „3 h 20 min“, „45 min“, „0 min“. */
export function dauer(minuten: number): string {
  const m = Math.max(0, Math.round(minuten));
  const h = Math.floor(m / 60);
  const r = m % 60;
  if (h === 0) return `${r} min`;
  return r === 0 ? `${h} h` : `${h} h ${r} min`;
}

/** Unterschied zur Vorwoche: „+1 h 10 min“, „−30 min“, „gleich“. */
export function unterschied(jetzt: number, vorher: number): string {
  const d = Math.round(jetzt - vorher);
  if (d === 0) return 'gleich';
  return `${d > 0 ? '+' : '−'}${dauer(Math.abs(d))}`;
}

/** Breite eines Balkens in Prozent des groessten Werts (0-100). */
export function breite(minuten: number, groesster: number): number {
  if (!(groesster > 0)) return 0;
  return Math.max(0, Math.min(100, Math.round((minuten / groesster) * 100)));
}
