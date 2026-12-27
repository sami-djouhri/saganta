// Auswahl fuer Massenaktionen in der Kontaktliste. Jede Funktion gibt eine
// neue Menge zurueck, damit Svelte die Aenderung sieht.

export function umschalten(auswahl: ReadonlySet<string>, id: string): Set<string> {
  const neu = new Set(auswahl);
  if (neu.has(id)) neu.delete(id);
  else neu.add(id);
  return neu;
}

/** Sind schon alle sichtbaren gewählt, fallen sie heraus, sonst kommen sie dazu. Unsichtbare bleiben, wie sie sind. */
export function alleSichtbaren(auswahl: ReadonlySet<string>, sichtbar: readonly string[]): Set<string> {
  const neu = new Set(auswahl);
  const alle = sichtbar.length > 0 && sichtbar.every((id) => neu.has(id));
  for (const id of sichtbar) {
    if (alle) neu.delete(id);
    else neu.add(id);
  }
  return neu;
}

export function alleGewaehlt(auswahl: ReadonlySet<string>, sichtbar: readonly string[]): boolean {
  return sichtbar.length > 0 && sichtbar.every((id) => auswahl.has(id));
}

/** Was nicht mehr in der Liste steht (gelöscht, anderswo verschoben), fällt aus der Auswahl. */
export function bereinigen(auswahl: ReadonlySet<string>, vorhanden: readonly string[]): Set<string> {
  const da = new Set(vorhanden);
  return new Set([...auswahl].filter((id) => da.has(id)));
}

export function anzahlText(n: number): string {
  return n === 1 ? '1 Kontakt' : `${n} Kontakte`;
}

/** Kennungen aus einem Formularfeld (kommagetrennt), ohne Leere und Doppelte. */
export function idsAusFeld(wert: FormDataEntryValue | null): string[] {
  if (typeof wert !== 'string') return [];
  return [...new Set(wert.split(',').map((s) => s.trim()).filter(Boolean))];
}
