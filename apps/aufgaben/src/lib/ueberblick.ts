/**
 * Ueberblick wie in der App (feature-aufgaben `Ueberblick.kt`, Stand 0.13.0):
 * Bereiche als Chips, alles Offene als eine Liste nach Prioritaet oder Frist
 * (die vier Felder der Matrix sind entfallen), Heute in Zuerst und Danach.
 * Dieselben Regeln wie in der App, die Tests sind dieselben.
 */
import type { Aufgabe, Liste } from './aufgaben-bff';
import { istOffen, istUeberfaellig, nachDringlichkeit, tagePlus } from './ordnen';

/** Alle Projektaufgaben als ein Chip; Projekte sind zu viele fuer je einen. */
export const BEREICH_PROJEKTE = 'p';
/** Weder Bereich noch Projekt. */
export const BEREICH_OHNE = 'o';

export interface BereichEintrag {
  /** `l-<id>` fuer einen Bereich des Dienstes, sonst BEREICH_PROJEKTE oder BEREICH_OHNE. */
  schluessel: string;
  name: string;
  offen: number;
  vertraulich: boolean;
}

/**
 * Die Chips: die Bereiche des Dienstes in seiner Reihenfolge (auch leere,
 * sonst springt die Reihe beim Abhaken), dahinter Projekte und Ohne nur, wenn
 * dort etwas offen ist.
 */
export function bereichsLeiste(alle: Aufgabe[], listen: Liste[]): BereichEintrag[] {
  const offen = alle.filter(istOffen);
  const bereiche = [...listen]
    .sort((a, b) => a.position - b.position)
    .map((l) => ({
      schluessel: `l-${l.id}`,
      name: l.name,
      offen: offen.filter((a) => a.liste_id === l.id).length,
      vertraulich: !!l.vertraulich,
    }));
  const projekte = offen.filter((a) => !!a.project_id).length;
  const ohne = offen.filter((a) => !a.project_id && !a.liste_id).length;
  if (projekte > 0) bereiche.push({ schluessel: BEREICH_PROJEKTE, name: 'Projekte', offen: projekte, vertraulich: false });
  if (ohne > 0) bereiche.push({ schluessel: BEREICH_OHNE, name: 'Ohne', offen: ohne, vertraulich: false });
  return bereiche;
}

/** Gehoert die Aufgabe zum gewaehlten Chip? `null` heisst alle. */
export function imBereich(a: Aufgabe, schluessel: string | null): boolean {
  if (schluessel === null) return true;
  if (schluessel === BEREICH_PROJEKTE) return !!a.project_id;
  if (schluessel === BEREICH_OHNE) return !a.project_id && !a.liste_id;
  if (schluessel.startsWith('l-')) return a.liste_id === schluessel.slice(2);
  return true;
}

export function istHoch(a: Aufgabe): boolean {
  return a.priority === 'hoch' || a.priority === 'dringend';
}

export type Sortierung = 'prioritaet' | 'frist' | 'neueste' | 'aelteste';
export const SORTIERUNG_NAME: Record<Sortierung, string> = {
  prioritaet: 'Priorität',
  frist: 'Frist',
  neueste: 'Neueste zuerst',
  aelteste: 'Älteste zuerst',
};
/** Kopfzeile der Liste („12 · nach Priorität“). */
export const SORTIERUNG_KOPF: Record<Sortierung, string> = {
  prioritaet: 'nach Priorität',
  frist: 'nach Frist',
  neueste: 'neueste zuerst',
  aelteste: 'älteste zuerst',
};
export const SORTIERUNGEN = Object.keys(SORTIERUNG_NAME) as Sortierung[];

/** Ein gemerkter Wert (localStorage), sonst Prioritaet. */
export function sortierungAus(wert: string | null | undefined): Sortierung {
  return SORTIERUNGEN.includes(wert as Sortierung) ? (wert as Sortierung) : 'prioritaet';
}

function nachFrist(a: Aufgabe, b: Aufgabe): number {
  return (a.due_date ?? '9999-99-99').localeCompare(b.due_date ?? '9999-99-99') || nachDringlichkeit(a, b);
}

/** Nach Anlagedatum; ohne Datum (aeltere Dienststaende) steht bei beiden Richtungen am Ende. */
function nachAlter(a: Aufgabe, b: Aufgabe, neueste: boolean): number {
  const da = a.angelegt_am ?? '';
  const db = b.angelegt_am ?? '';
  if (!da !== !db) return da ? -1 : 1;
  const d = neueste ? db.localeCompare(da) : da.localeCompare(db);
  return d || nachDringlichkeit(a, b);
}

/**
 * Offenes als eine Liste: zuerst das Ueberfaellige (aelteste Frist oben), dann
 * nach Prioritaet und darin nach Frist, oder nach Frist und darin nach
 * Prioritaet. Ohne Frist steht bei `frist` am Ende. Nach Alter ohne
 * Ueberfaelliges vorn: wer so sortiert, will genau die Reihenfolge sehen.
 */
export function sortiert(alle: Aufgabe[], heute: string, nach: Sortierung): Aufgabe[] {
  if (nach === 'neueste' || nach === 'aelteste') {
    return alle.filter(istOffen).sort((a, b) => nachAlter(a, b, nach === 'neueste'));
  }
  return alle
    .filter(istOffen)
    .sort((a, b) => {
      const ua = istUeberfaellig(a, heute);
      const ub = istUeberfaellig(b, heute);
      if (ua !== ub) return ua ? -1 : 1;
      if (ua) return nachFrist(a, b);
      return nach === 'frist' ? nachFrist(a, b) : nachDringlichkeit(a, b);
    });
}

/**
 * Heute in zwei Abschnitten: zuerst, was ueberfaellig ist oder hohe
 * Prioritaet hat, danach der Rest. Ueberfaelliges steht ganz oben.
 */
export function heuteTeilen(tag: Aufgabe[], heute: string): { zuerst: Aufgabe[]; danach: Aufgabe[] } {
  const zuerst = tag.filter((a) => istUeberfaellig(a, heute) || istHoch(a));
  const danach = tag.filter((a) => !zuerst.includes(a));
  zuerst.sort((a, b) => Number(!istUeberfaellig(a, heute)) - Number(!istUeberfaellig(b, heute)) || nachDringlichkeit(a, b));
  danach.sort(nachDringlichkeit);
  return { zuerst, danach };
}

/** Heute Erledigtes, das Neueste zuerst. */
export function heuteErledigt(alle: Aufgabe[], heute: string): Aufgabe[] {
  return alle
    .filter((a) => !istOffen(a) && (a.completed_at ?? '').slice(0, 10) === heute)
    .sort((a, b) => (b.completed_at ?? '').localeCompare(a.completed_at ?? ''));
}

/** `ueber` ist rot, nur das (seit 0.12.0); `bald` bis sechs Tage, `ruhig` spaeter. */
export type Dringlichkeit = 'ueber' | 'bald' | 'ruhig';

const KURZTAGE = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa'];

function tageZwischen(von: string, bis: string): number {
  const ms = (d: string) => {
    const [j, m, t] = d.split('-').map(Number);
    return Date.UTC(j!, m! - 1, t!);
  };
  return Math.round((ms(bis) - ms(von)) / 86_400_000);
}

export function fristEtikett(a: Pick<Aufgabe, 'due_date'>, heute: string): { text: string; d: Dringlichkeit } | null {
  if (!a.due_date) return null;
  const tage = tageZwischen(heute, a.due_date);
  if (tage < 0) return { text: tage === -1 ? '1 Tag drüber' : `${-tage} Tage drüber`, d: 'ueber' };
  if (tage === 0) return { text: 'bis heute', d: 'bald' };
  if (tage === 1) return { text: 'bis morgen', d: 'bald' };
  const [j, m, t] = a.due_date.split('-').map(Number);
  if (tage <= 6) return { text: `bis ${KURZTAGE[new Date(Date.UTC(j!, m! - 1, t!)).getUTCDay()]}`, d: 'bald' };
  return { text: `bis ${String(t).padStart(2, '0')}.${String(m).padStart(2, '0')}.`, d: 'ruhig' };
}

/**
 * Die Knoepfe fuer „Spätestens bis": heute, der kommende Freitag (ab Freitag
 * der naechste), Monatsende. Doppelte Tage fallen weg; `null` heisst ohne Frist.
 */
export function fristVorschlaege(heute: string): { name: string; datum: string | null }[] {
  const [j, m, t] = heute.split('-').map(Number);
  const wt = new Date(Date.UTC(j!, m! - 1, t!)).getUTCDay();
  const freitag = tagePlus(heute, ((5 - wt + 7) % 7) || 7);
  const ende = new Date(Date.UTC(j!, m!, 0));
  const monatsende = `${j}-${String(m).padStart(2, '0')}-${String(ende.getUTCDate()).padStart(2, '0')}`;
  const tage = new Map<string, string>();
  for (const [d, name] of [
    [heute, 'heute'],
    [freitag, `Fr ${freitag.slice(8)}.`],
    [monatsende, 'Monatsende'],
  ] as const) {
    if (!tage.has(d)) tage.set(d, name);
  }
  return [{ name: 'ohne', datum: null }, ...[...tage.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([d, name]) => ({ name, datum: d }))];
}
