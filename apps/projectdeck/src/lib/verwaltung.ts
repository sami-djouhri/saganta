import { PROJECT_STATUS } from './meta';
import type { LogbuchEintrag } from './types';

/** „45 min", „2 h", „1:30 h"; 0 ergibt „0 min". */
export function dauer(minuten: number): string {
  const m = Math.max(0, Math.round(minuten));
  if (m < 60) return `${m} min`;
  const rest = m % 60;
  return rest === 0 ? `${m / 60} h` : `${Math.floor(m / 60)}:${String(rest).padStart(2, '0')} h`;
}

const statusName = (s: string | null) => (s ? (PROJECT_STATUS[s] ?? s) : null);

/** Ein Logbuch-Eintrag als Satz. */
export function satz(e: LogbuchEintrag): string {
  switch (e.art) {
    case 'angelegt':
      return 'Projekt angelegt';
    case 'status':
      return `Status: ${[statusName(e.alt), statusName(e.neu)].filter(Boolean).join(' → ')}`;
    case 'schritt':
      return e.neu ? `Nächster Schritt: ${e.neu}` : 'Nächster Schritt entfernt';
    case 'budget': {
      const neu = Number(e.neu ?? 0) || 0;
      return neu === 0 ? 'Wochenbudget entfernt' : `Wochenbudget: ${dauer(neu)}`;
    }
    case 'meilenstein':
      return `Meilenstein erreicht: ${e.text ?? ''}`;
    case 'erledigt':
      return `Erledigt: ${e.text ?? ''}${e.dauer_min ? ` (${dauer(e.dauer_min)})` : ''}`;
    case 'durchsicht':
      return `Durchsicht${e.text?.trim() ? `: ${e.text}` : ''}`;
    default:
      return e.text ?? '';
  }
}

/** „diese Woche 1:30 h von 3 h verplant", ohne Budget `null`. */
export function budgetZeile(budgetMin: number, verplantMin: number): string | null {
  return budgetMin > 0 ? `diese Woche ${dauer(verplantMin)} von ${dauer(budgetMin)} verplant` : null;
}

/** Tage seit der letzten Arbeit; `null` ohne Angabe. Beide als `YYYY-MM-DD`. */
export function tageSeit(letzte: string | null | undefined, heute: string): number | null {
  if (!letzte) return null;
  const a = Date.parse(`${letzte.slice(0, 10)}T12:00:00Z`);
  const b = Date.parse(`${heute.slice(0, 10)}T12:00:00Z`);
  if (Number.isNaN(a) || Number.isNaN(b)) return null;
  return Math.round((b - a) / 86_400_000);
}

/**
 * Stunden je Woche aus der Eingabe, in Minuten: „2", „1,5", „1.5", „1:30".
 * Leer ergibt 0 (kein Budget), Unlesbares `null`.
 */
export function stundenLesen(text: string): number | null {
  const t = text.trim().replace(/h$/i, '').trim();
  if (!t) return 0;
  if (t.includes(':')) {
    const [h, m] = t.split(':', 2);
    if (!/^\d+$/.test(h ?? '') || !/^\d{1,2}$/.test(m ?? '')) return null;
    const minuten = Number(m);
    if (minuten > 59) return null;
    const summe = Number(h) * 60 + minuten;
    return summe <= 168 * 60 ? summe : null;
  }
  if (!/^\d+([.,]\d+)?$/.test(t)) return null;
  const zahl = Number(t.replace(',', '.'));
  return zahl > 168 ? null : Math.round(zahl * 60);
}

/** Minuten als Vorbelegung des Eingabefelds: 90 → „1:30", 120 → „2", 0 → „". */
export function stundenText(minuten: number | null | undefined): string {
  const m = minuten ?? 0;
  if (m <= 0) return '';
  return m % 60 === 0 ? String(m / 60) : `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`;
}

/** „zuletzt gearbeitet gestern" und so weiter. */
export function zuletzt(tage: number | null): string {
  if (tage === null) return 'noch keine Arbeit gezählt';
  if (tage <= 0) return 'zuletzt gearbeitet heute';
  if (tage === 1) return 'zuletzt gearbeitet gestern';
  return `zuletzt gearbeitet vor ${tage} Tagen`;
}
