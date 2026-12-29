import type { KalenderEvent } from '#lib/kalender-bff.ts';
import { dayKeyOf, dayTypeKeyOf, inclusiveEndKey, isHolidayEvent, monthGridDays, shiftDay } from '#lib/cal.ts';

export interface JahrTag {
  /** arbeit | schule | urlaub | krank, sonst null. */
  typ: string | null;
  /** Name des Feiertags; er geht dem Tagestyp vor. */
  feiertag: string | null;
  /** Termine ausser Tagestyp und Feiertag. */
  anzahl: number;
}

export function jahrMonate(jahr: number): string[] {
  return Array.from({ length: 12 }, (_, i) => `${jahr}-${String(i + 1).padStart(2, '0')}`);
}

/** Erster und letzter Tag eines Monats `YYYY-MM`. */
export function monatsGrenzen(monat: string): [string, string] {
  const [j, m] = monat.split('-').map(Number) as [number, number];
  const letzter = new Date(Date.UTC(j, m, 0)).getUTCDate();
  return [`${monat}-01`, `${monat}-${String(letzter).padStart(2, '0')}`];
}

/** Jahr aus `?jahr=`, sonst das laufende; ausserhalb 1970..2100 ebenfalls das laufende. */
export function jahrAus(param: string | null, heute: string): number {
  const n = Number(param);
  return /^\d{4}$/.test(param ?? '') && n >= 1970 && n <= 2100 ? n : Number(heute.slice(0, 4));
}

/** Ein Monat als Raster wie die Monatsansicht, Tage anderer Monate als null. */
export function monatsRaster(monat: string): (string | null)[] {
  return monthGridDays(monat).map((d) => (d.slice(0, 7) === monat ? d : null));
}

/** Vorrang der Tagestypen (Hausregel: Feiertag > Urlaub > Schule > Arbeit), krank vor allem. */
const RANG: Record<string, number> = { krank: 0, urlaub: 1, schule: 2, arbeit: 3 };

export function jahrTage(events: readonly KalenderEvent[]): Map<string, JahrTag> {
  const m = new Map<string, JahrTag>();
  const tag = (k: string): JahrTag => {
    let t = m.get(k);
    if (!t) {
      t = { typ: null, feiertag: null, anzahl: 0 };
      m.set(k, t);
    }
    return t;
  };
  // Ganztaegige Spannen ueber alle Tage, mit Deckel gegen kaputte Daten.
  const spanne = (ev: KalenderEvent, f: (k: string) => void) => {
    const start = dayKeyOf(ev);
    if (!start) return;
    const ende = inclusiveEndKey(ev);
    let d = start;
    for (let i = 0; i < 60 && d <= ende; i++) {
      f(d);
      d = shiftDay(d, 1);
    }
  };
  const gezaehlt = new Set<string>();
  for (const ev of events) {
    const typ = dayTypeKeyOf(ev);
    if (typ) {
      spanne(ev, (k) => {
        const t = tag(k);
        if (!t.typ || (RANG[typ] ?? 9) < (RANG[t.typ] ?? 9)) t.typ = typ;
      });
    } else if (isHolidayEvent(ev)) {
      spanne(ev, (k) => (tag(k).feiertag ??= ev.title));
    } else if (ev.all_day) {
      spanne(ev, (k) => {
        if (!gezaehlt.has(`${ev.id}|${k}`)) {
          gezaehlt.add(`${ev.id}|${k}`);
          tag(k).anzahl++;
        }
      });
    } else {
      const k = dayKeyOf(ev);
      if (k && !gezaehlt.has(`${ev.id}|${k}`)) {
        gezaehlt.add(`${ev.id}|${k}`);
        tag(k).anzahl++;
      }
    }
  }
  return m;
}
