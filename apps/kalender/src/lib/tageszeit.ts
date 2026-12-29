import type { KalenderEvent } from '#lib/kalender-bff.ts';
import { dayKeyOf, endMinuteOfDay, isMultiDay, minutesOfDay, startOf } from '#lib/cal.ts';

/** Wacher Tag wie in der App (Luecken.kt: 07:00 bis 21:00). */
export const WACH_AB = 7 * 60;
export const WACH_BIS = 21 * 60;

export interface Tageszeit {
  /** Minuten mit Termin, Ueberschneidungen einmal. */
  verplant: number;
  /** Freie Minuten im wachen Tag; heute erst ab jetzt. */
  frei: number;
}

function vereinigt(spannen: [number, number][]): [number, number][] {
  const sortiert = [...spannen].sort((a, b) => a[0] - b[0]);
  const aus: [number, number][] = [];
  for (const [von, bis] of sortiert) {
    const letzte = aus[aus.length - 1];
    if (letzte && von <= letzte[1]) letzte[1] = Math.max(letzte[1], bis);
    else aus.push([von, bis]);
  }
  return aus;
}

/**
 * `jetztMinute` nur fuer heute setzen: dann zaehlt frei erst ab jetzt.
 * Ganztaegige und mehrtaegige Eintraege belegen keine Uhrzeit und zaehlen nicht.
 */
export function tageszeit(events: readonly KalenderEvent[], tag: string, jetztMinute: number | null = null): Tageszeit {
  const spannen: [number, number][] = [];
  for (const ev of events) {
    if (ev.all_day || isMultiDay(ev) || dayKeyOf(ev) !== tag || !startOf(ev)) continue;
    const von = minutesOfDay(startOf(ev));
    const bis = endMinuteOfDay(ev);
    if (bis > von) spannen.push([von, bis]);
  }
  const belegt = vereinigt(spannen);
  const verplant = belegt.reduce((n, [a, b]) => n + (b - a), 0);
  const ab = Math.max(WACH_AB, jetztMinute ?? 0);
  let frei = Math.max(0, WACH_BIS - ab);
  for (const [a, b] of belegt) frei -= Math.max(0, Math.min(b, WACH_BIS) - Math.max(a, ab));
  return { verplant, frei: Math.max(0, frei) };
}

/** „5 h 30“ / „45 min“ / „0 min“. */
export function dauerKurzText(min: number): string {
  const h = Math.floor(min / 60);
  const m = min % 60;
  if (h === 0) return `${m} min`;
  return m === 0 ? `${h} h` : `${h} h ${String(m).padStart(2, '0')}`;
}
