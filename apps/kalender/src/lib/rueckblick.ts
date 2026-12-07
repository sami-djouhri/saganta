export interface Rueckblick {
  date?: string;
  what_went_well: string | null;
  blockers: string | null;
  carry_over_to_tomorrow: string | null;
  energy_level: string | null;
}

/** Energie-Schluessel des Dienstes und wie sie hier heissen (wie die App). */
export const ENERGIE: [string, string][] = [
  ['low', 'niedrig'],
  ['medium', 'mittel'],
  ['high', 'hoch'],
];

export function energieText(wert: string | null | undefined): string | null {
  return ENERGIE.find(([k]) => k === wert)?.[1] ?? null;
}

/** Nichts eingetragen: kein Rueckblick oder nur leere Felder. */
export function istLeer(r: Rueckblick | null | undefined): boolean {
  if (!r) return true;
  return [r.what_went_well, r.blockers, r.carry_over_to_tomorrow, r.energy_level].every(
    (w) => !w || !String(w).trim(),
  );
}

/** Die Zeilen der Kurzfassung, nur was eingetragen ist. */
export function zeilen(r: Rueckblick | null | undefined): [string, string][] {
  if (!r) return [];
  const alle: [string, string | null][] = [
    ['Gut', r.what_went_well],
    ['Gebremst', r.blockers],
    ['Morgen', r.carry_over_to_tomorrow],
    ['Energie', energieText(r.energy_level)],
  ];
  return alle.filter((z): z is [string, string] => !!z[1] && !!z[1].trim());
}

/**
 * Rumpf fuer das Speichern. Alle vier Felder gehen immer mit, leer als
 * `null`: ein geleertes Feld soll leer werden, nicht den alten Text behalten
 * (der Dienst setzt nur, was mitkommt). Unbekannte Energie wird zu `null`.
 */
export function rumpf(eingabe: Partial<Record<keyof Rueckblick, unknown>>): Rueckblick {
  const text = (w: unknown): string | null => {
    const s = typeof w === 'string' ? w.trim().slice(0, 4000) : '';
    return s ? s : null;
  };
  const energie = typeof eingabe.energy_level === 'string' ? eingabe.energy_level : '';
  return {
    what_went_well: text(eingabe.what_went_well),
    blockers: text(eingabe.blockers),
    carry_over_to_tomorrow: text(eingabe.carry_over_to_tomorrow),
    energy_level: ENERGIE.some(([k]) => k === energie) ? energie : null,
  };
}

/** Rueckblick nur fuer Tage, die schon begonnen haben (wie die App). */
export function rueckblickMoeglich(tag: string, heute: string): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(tag) && tag <= heute;
}
