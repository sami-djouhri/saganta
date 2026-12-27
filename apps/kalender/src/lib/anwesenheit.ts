export interface AnwesenheitsFrage {
  art: 'frueher_schluss' | 'was_ist_heute';
  tag: string;
  tagestyp: 'arbeit' | 'schule';
  /** Berliner Wanduhr ohne Zone, `YYYY-MM-DDTHH:MM`; nur bei `frueher_schluss`. */
  ankunft: string | null;
  ende_geplant: string;
  text: string;
  antworten: { wert: string; text: string }[];
}

export const ANWESENHEIT_ANTWORTEN = ['feierabend', 'krank', 'nur_kurz', 'frei', 'homeoffice', 'handy_vergessen'];

/** Formular-Felder zu einem Rumpf fuer den Dienst, oder null bei Unsinn. */
export function anwesenheitRumpf(art: string, antwort: string, ankunft: string): Record<string, string> | null {
  if (art !== 'frueher_schluss' && art !== 'was_ist_heute') return null;
  if (!ANWESENHEIT_ANTWORTEN.includes(antwort)) return null;
  const rumpf: Record<string, string> = { art, antwort };
  if (art === 'frueher_schluss') {
    if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(ankunft)) return null;
    rumpf.ankunft = ankunft;
  }
  return rumpf;
}
