import type { NotizKurz } from './types';

export interface Gruppe<T extends NotizKurz = NotizKurz> {
  schluessel: string;
  titel: string;
  notizen: T[];
  /** Auf: alle Zeilen bis zur Mehr-Kachel. Zu: nur das Band. */
  offen: boolean;
}

/** So viele Zeilen zeigt eine Gruppe, bevor die Kachel „Alle N zeigen“ kommt. */
export const ZEILEN_JE_GRUPPE = 6;

const MONATE = [
  'Januar', 'Februar', 'März', 'April', 'Mai', 'Juni',
  'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember',
];

/** Der Dienst liefert naives UTC ohne Zone; ohne das `Z` laese der Browser Ortszeit. */
export function alsDatum(roh: string): Date {
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(roh) ? roh : `${roh}Z`);
}

function tagBeginn(d: Date): number {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

/** Montag der Woche von `d`, 00:00 Ortszeit. */
function wochenBeginn(d: Date): number {
  const tag = (d.getDay() + 6) % 7;
  return tagBeginn(new Date(d.getFullYear(), d.getMonth(), d.getDate() - tag));
}

/**
 * Gruppen in Anzeigereihenfolge. `jetzt` ist ein Parameter, damit der Test
 * nicht vom Kalendertag abhängt. Die Reihenfolge innerhalb einer Gruppe bleibt
 * die des Dienstes.
 */
export function gruppieren<T extends NotizKurz>(notizen: T[], jetzt: Date = new Date()): Gruppe<T>[] {
  const heute = tagBeginn(jetzt);
  const woche = wochenBeginn(jetzt);
  const gruppen = new Map<string, Gruppe<T>>();
  const neu = (schluessel: string, titel: string, offen: boolean) => {
    let g = gruppen.get(schluessel);
    if (!g) {
      g = { schluessel, titel, notizen: [], offen };
      gruppen.set(schluessel, g);
    }
    return g;
  };
  // Die zwei jüngsten Monate stehen offen, ältere nur als Band mit Zähler.
  const offenAb = new Date(jetzt.getFullYear(), jetzt.getMonth() - 1, 1).getTime();

  for (const n of notizen) {
    if (n.angeheftet) {
      neu('angeheftet', 'Angeheftet', true).notizen.push(n);
      continue;
    }
    const d = alsDatum(n.geaendert_am);
    const t = d.getTime();
    if (Number.isNaN(t)) {
      neu('ohne-datum', 'Ohne Datum', false).notizen.push(n);
    } else if (t >= heute) {
      neu('heute', 'Heute', true).notizen.push(n);
    } else if (t >= woche) {
      neu('woche', 'Diese Woche', true).notizen.push(n);
    } else {
      const schluessel = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
      const monat = MONATE[d.getMonth()] ?? '';
      const titel = d.getFullYear() === jetzt.getFullYear() ? monat : `${monat} ${d.getFullYear()}`;
      neu(schluessel, titel, new Date(d.getFullYear(), d.getMonth(), 1).getTime() >= offenAb).notizen.push(n);
    }
  }
  // Feste Reihenfolge, unabhängig von der Folge der Notizen: Angeheftet,
  // Heute, Woche, Monate absteigend, ohne Datum zuletzt.
  const rang = (k: string) =>
    k === 'angeheftet' ? '0' : k === 'heute' ? '1' : k === 'woche' ? '2' : k === 'ohne-datum' ? '9' : `3${999999 - Number(k.replace('-', ''))}`;
  return [...gruppen.values()].sort((a, b) => rang(a.schluessel).localeCompare(rang(b.schluessel)));
}

export interface AufgabenStand {
  /** Anteil erledigter in Prozent, für den Ring. */
  prozent: number;
  offen: number;
  erledigt: number;
  /** Alle erledigt (und mindestens eine). */
  voll: boolean;
}

/** Ring je Notiz; `null` ohne verknüpfte Aufgaben oder bei unbekanntem Stand. */
export function standVon(n: { aufgaben_offen?: number | null; aufgaben_erledigt?: number | null }): AufgabenStand | null {
  const offen = n.aufgaben_offen ?? null;
  const erledigt = n.aufgaben_erledigt ?? null;
  if (offen === null || erledigt === null || offen + erledigt === 0) return null;
  return {
    prozent: Math.round((erledigt / (offen + erledigt)) * 100),
    offen,
    erledigt,
    voll: offen === 0,
  };
}
