
export interface ProjektAufgabe {
  id: string;
  titel: string;
  prioritaet: 'hoch' | 'mittel' | 'niedrig';
  faellig: string | null;
  ueberfaellig: boolean;
}

export interface ProjektAufgabenListe {
  aufgaben: ProjektAufgabe[];
  weitere: number;
}

const RANG: Record<ProjektAufgabe['prioritaet'], number> = { hoch: 0, mittel: 1, niedrig: 2 };

function prio(wert: unknown): ProjektAufgabe['prioritaet'] {
  return wert === 'hoch' || wert === 'niedrig' ? wert : 'mittel';
}

/**
 * Ueberfaellige zuerst, dann nach Prioritaet, dann nach Faelligkeit (ohne Datum
 * zuletzt). Erledigte und kaputte Zeilen fallen weg. `heute` als YYYY-MM-DD.
 */
export function offeneAufgaben(roh: unknown, heute: string, hoechstens = 8): ProjektAufgabenListe {
  if (!Array.isArray(roh)) return { aufgaben: [], weitere: 0 };
  const alle: ProjektAufgabe[] = [];
  for (const a of roh as Record<string, unknown>[]) {
    if (!a || typeof a.id !== 'string' || typeof a.titel !== 'string' || a.erledigt === true) continue;
    const faellig = typeof a.faellig === 'string' && /^\d{4}-\d{2}-\d{2}/.test(a.faellig) ? a.faellig.slice(0, 10) : null;
    alle.push({ id: a.id, titel: a.titel, prioritaet: prio(a.prioritaet), faellig, ueberfaellig: !!faellig && faellig < heute });
  }
  alle.sort(
    (x, y) =>
      Number(y.ueberfaellig) - Number(x.ueberfaellig) ||
      RANG[x.prioritaet] - RANG[y.prioritaet] ||
      (x.faellig ?? '9999').localeCompare(y.faellig ?? '9999'),
  );
  return { aufgaben: alle.slice(0, hoechstens), weitere: Math.max(0, alle.length - hoechstens) };
}
