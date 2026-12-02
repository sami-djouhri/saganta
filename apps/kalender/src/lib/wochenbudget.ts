
/** Eine Zeile aus `GET /api/wochenbudget` des ProjectDecks. */
export interface BudgetProjekt {
  id: number;
  slug: string;
  name: string;
  budget_min: number;
  geleistet_min: number;
  verplant_min: number;
  frei_min: number | null;
}

export interface Wochenbudget {
  woche_von?: string;
  projekte: BudgetProjekt[];
  termine_fehlen: boolean;
  aufgaben_fehlen: boolean;
}

/** „45 min", „2 h", „1:30 h", wie im ProjectDeck. */
export function dauer(minuten: number): string {
  const m = Math.max(0, Math.round(minuten));
  if (m < 60) return `${m} min`;
  const rest = m % 60;
  return rest === 0 ? `${m / 60} h` : `${Math.floor(m / 60)}:${String(rest).padStart(2, '0')} h`;
}

/** Nur Antworten mit lesbarer Liste; alles andere ist „nicht abrufbar". */
export function alsWochenbudget(roh: unknown): Wochenbudget | null {
  if (!roh || typeof roh !== 'object' || !Array.isArray((roh as Wochenbudget).projekte)) return null;
  const r = roh as Wochenbudget;
  return {
    woche_von: r.woche_von,
    projekte: r.projekte.filter((p) => typeof p?.slug === 'string' && (p.budget_min ?? 0) > 0),
    termine_fehlen: !!r.termine_fehlen,
    aufgaben_fehlen: !!r.aufgaben_fehlen,
  };
}

/**
 * Reihenfolge: zuerst, was noch am meisten Zeit offen hat; ausgeschoepfte
 * Projekte ans Ende. Bei Gleichstand nach Name.
 */
export function nachOffen(projekte: BudgetProjekt[]): BudgetProjekt[] {
  return [...projekte].sort(
    (a, b) => (b.frei_min ?? 0) - (a.frei_min ?? 0) || a.name.localeCompare(b.name, 'de'),
  );
}

/**
 * Wie lang der vorgeschlagene Termin wird: eine Stunde, weniger, wenn nur
 * noch weniger frei ist (aber mindestens 15 Minuten), und eine Stunde, wenn
 * das Budget schon voll ist (man plant dann bewusst darueber).
 */
export function vorschlagMinuten(p: BudgetProjekt): number {
  const frei = p.frei_min ?? 0;
  if (frei <= 0) return 60;
  return Math.max(15, Math.min(60, Math.round(frei / 15) * 15));
}

/** Start und Ende des Vorschlags als `HH:MM`, ab der naechsten vollen Stunde, hoechstens bis 23:59. */
export function vorschlagZeit(jetztStunde: number, minuten: number): { start: string; ende: string } {
  const startH = Math.min(22, Math.max(0, jetztStunde + 1));
  const endeMin = Math.min(23 * 60 + 59, startH * 60 + minuten);
  const hhmm = (m: number) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
  return { start: hhmm(startH * 60), ende: hhmm(endeMin) };
}
