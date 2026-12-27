import type { BriefingAbschnitt } from './briefing-api';

export interface Marke {
  nr: number;
  startMs: number;
  endeMs: number;
}

export function markenAus(abschnitte: BriefingAbschnitt[], dateiMs?: number | null): Marke[] {
  let t = 0;
  const marken: Marke[] = [];
  for (const a of [...abschnitte].sort((x, y) => x.nr - y.nr)) {
    const d = a.dauer_s;
    if (d == null || d <= 0) continue;
    const start = t;
    t += Math.trunc(d * 1000);
    marken.push({ nr: a.nr, startMs: start, endeMs: t });
  }
  if (dateiMs == null || dateiMs <= 0) return marken;
  return marken.filter((m) => m.startMs < dateiMs).map((m) => ({ ...m, endeMs: Math.min(m.endeMs, dateiMs) }));
}

/** Der Abschnitt, der bei `positionMs` laeuft; null vor dem Anfang oder nach dem Ende. */
export function markeBei(marken: Marke[], positionMs: number): Marke | null {
  return marken.find((m) => positionMs >= m.startMs && positionMs < m.endeMs) ?? null;
}

/** `m:ss` fuer die Anzeige. */
export function zeit(ms: number): string {
  const s = Math.floor(ms / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}
