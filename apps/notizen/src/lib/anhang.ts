/** Anzeige und Rückfrage für Anhänge einer Notiz. */

export function groesseText(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/**
 * Rückfrage vor dem Löschen eines Anhangs, Wortlaut wie in der App (Notizen 0.21.1).
 *
 * Der Dienst löscht einen Anhang samt Ablage-Datei endgültig. Die Frage sagt das
 * ausdrücklich, weil die Notiz daneben „30 Tage im Papierkorb“ verspricht und wer
 * das kennt, es hier auch erwartet.
 */
export function anhangLoeschenFrage(dateiname: string, bytes: number): string {
  return (
    `Anhang löschen?\n\n„${dateiname}“ (${groesseText(bytes)}) wird endgültig gelöscht. ` +
    'Anhänge kommen nicht in den Papierkorb.'
  );
}
