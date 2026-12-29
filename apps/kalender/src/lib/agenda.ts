import type { KalenderEvent } from '#lib/kalender-bff.ts';
import { byStart, dayKeyOf, endOf, fmtTime, inclusiveEndKey, isMultiDay, shiftDay, startOf } from '#lib/cal.ts';

export interface AgendaEintrag {
  ev: KalenderEvent;
  /** Der Tag, unter dem der Eintrag steht. */
  tag: string;
  /** 1-basiert; bei eintaegigen Terminen 1 von 1. */
  tagNr: number;
  tageGesamt: number;
}

/** Hoechstens so viele Tage je Termin, gegen kaputte Enddaten. */
const DECKEL = 400;

function tageZwischen(von: string, bis: string): number {
  return Math.round((Date.parse(`${bis}T12:00:00Z`) - Date.parse(`${von}T12:00:00Z`)) / 86_400_000);
}

/** Fortsetzungen und ganztaegige stehen oben, dann nach Beginn. */
function rang(e: AgendaEintrag): number {
  return e.ev.all_day || e.tagNr > 1 ? 0 : 1;
}

/**
 * Gruppiert Termine nach Tagen im Fenster `von` bis `bis` (beide einschliesslich,
 * `bis` null = offen). Mehrtaegige stehen an jedem Tag, den sie beruehren.
 */
export function agendaTage(
  items: readonly KalenderEvent[],
  von: string,
  bis: string | null,
): [string, AgendaEintrag[]][] {
  const map = new Map<string, AgendaEintrag[]>();
  const gesehen = new Set<string>();
  for (const ev of items) {
    const start = dayKeyOf(ev);
    if (!start) continue;
    const spanne = ev.all_day || isMultiDay(ev);
    const ende = spanne ? inclusiveEndKey(ev) : start;
    const gesamt = Math.min(DECKEL, tageZwischen(start, ende) + 1);
    let tag = start < von ? von : start;
    let nr = tageZwischen(start, tag) + 1;
    for (; nr <= gesamt && tag <= ende && (bis === null || tag <= bis); nr++) {
      // Dieselbe Kennung kann doppelt geliefert werden; je Tag nur einmal.
      const schluessel = `${ev.id}|${tag}`;
      if (!gesehen.has(schluessel)) {
        gesehen.add(schluessel);
        const liste = map.get(tag) ?? [];
        liste.push({ ev, tag, tagNr: nr, tageGesamt: gesamt });
        map.set(tag, liste);
      }
      tag = shiftDay(tag, 1);
    }
  }
  for (const liste of map.values()) liste.sort((a, b) => rang(a) - rang(b) || byStart(a.ev, b.ev));
  return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]));
}

/** Zeitspalte in zwei Zeilen: oben gross, unten klein. */
export function agendaZeit(e: AgendaEintrag): [string, string] {
  const teil = e.tageGesamt > 1 ? `Tag ${e.tagNr}/${e.tageGesamt}` : '';
  if (e.ev.all_day) return ['ganztags', teil];
  const s = fmtTime(startOf(e.ev));
  if (e.tageGesamt > 1) {
    if (e.tagNr === 1) return [`ab ${s}`, teil];
    if (e.tagNr === e.tageGesamt) return [`bis ${fmtTime(endOf(e.ev))}`, teil];
    return ['ganztags', teil];
  }
  const ende = endOf(e.ev) ? fmtTime(endOf(e.ev)) : '';
  return [s, ende && ende !== s ? ende : ''];
}

/**
 * Wo heute die Jetzt-Linie steht: Index des ersten Eintrags, der noch nicht
 * begonnen hat. Null, wenn heute nichts mit Uhrzeit liegt (dann keine Linie).
 */
export function jetztIndex(eintraege: readonly AgendaEintrag[], nowMs: number): number | null {
  let mitZeit = false;
  for (let i = 0; i < eintraege.length; i++) {
    const e = eintraege[i]!;
    if (rang(e) === 0) continue;
    mitZeit = true;
    const t = Date.parse(startOf(e.ev));
    if (!Number.isNaN(t) && t > nowMs) return i;
  }
  return mitZeit ? eintraege.length : null;
}
