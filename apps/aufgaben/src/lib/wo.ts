export const WO_WERTE = ['rechner', 'telefon', 'unterwegs', 'ort'] as const;
export type Wo = (typeof WO_WERTE)[number];

export const WO_STIL: Record<Wo, { label: string; etikett: string }> = {
  rechner: { label: 'am Rechner', etikett: '⌨ am Rechner' },
  telefon: { label: 'am Telefon', etikett: '☎ am Telefon' },
  unterwegs: { label: 'unterwegs (Besorgung)', etikett: '⇢ unterwegs' },
  ort: { label: 'an einem bestimmten Ort', etikett: '⌖' },
};

export function istWo(wert: unknown): wert is Wo {
  return typeof wert === 'string' && (WO_WERTE as readonly string[]).includes(wert);
}

/** Formularwerte in Dienstfelder; leeres `wo` heisst ausdruecklich „egal“ (null). */
export function woAus(
  wo: string | null,
  ortName: string | null,
): { wo: Wo | null; ort_name: string | null } | { fehler: string } {
  const w = (wo ?? '').trim();
  if (!w) return { wo: null, ort_name: null };
  if (!istWo(w)) return { fehler: 'Unbekannte Angabe bei „Wo“.' };
  if (w !== 'ort') return { wo: w, ort_name: null };
  const name = (ortName ?? '').trim();
  if (!name) return { fehler: 'Ein bestimmter Ort braucht einen Namen.' };
  if (name.length > 100) return { fehler: 'Der Ortsname ist laenger als 100 Zeichen.' };
  return { wo: 'ort', ort_name: name };
}

/** Etikett fuer die Aufgabenzeile, oder null ohne Angabe. */
export function woEtikett(wo: string | null | undefined, ortName: string | null | undefined): string | null {
  if (!istWo(wo)) return null;
  if (wo === 'ort') return ortName ? `${WO_STIL.ort.etikett} ${ortName}` : null;
  return WO_STIL[wo].etikett;
}
