
/** Status 0 steht fuer "keine Antwort" (Netz weg, Dienst schlaeft, CORS). */
export function ursacheAusStatus(status: number, dienst = 'Der Dienst'): string {
  if (status === 0) return `${dienst} ist gerade nicht erreichbar.`;
  if (status === 401) return 'Die Anmeldung ist abgelaufen, bitte neu anmelden.';
  if (status === 403) return 'Dafür fehlt die Berechtigung.';
  if (status === 404) return 'Das gibt es nicht mehr.';
  if (status === 408 || status === 504) return `${dienst} hat zu lange gebraucht.`;
  if (status === 409) return 'Das wurde inzwischen woanders geändert.';
  if (status === 413) return 'Das ist zu groß.';
  if (status === 422 || status === 400) return 'Eine Angabe passt nicht.';
  if (status === 429) return 'Zu viele Anfragen, gleich noch einmal.';
  if (status === 502 || status === 503) return `${dienst} antwortet gerade nicht.`;
  if (status >= 500) return `${dienst} hat einen Fehler gemeldet (${status}).`;
  return `${dienst} meldet ${status}.`;
}

/**
 * Aus einem beliebigen Wurf eine Ursache machen. Erkennt ein Feld `status`
 * (SvelteKit-HttpError, eigene Dienstfehler) und Netzfehler von fetch; sonst
 * die Nachricht, wenn sie wie ein Satz aussieht, und als letzter Ausweg die
 * Erreichbarkeit.
 */
export function ursacheVon(fehler: unknown, dienst = 'Der Dienst'): string {
  if (fehler && typeof fehler === 'object') {
    const status = (fehler as { status?: unknown }).status;
    if (typeof status === 'number') return ursacheAusStatus(status, dienst);
    if (fehler instanceof TypeError) return ursacheAusStatus(0, dienst);
    const nachricht = (fehler as { message?: unknown }).message;
    if (typeof nachricht === 'string' && istSatz(nachricht)) return nachricht;
  }
  if (typeof fehler === 'string' && istSatz(fehler)) return fehler;
  return ursacheAusStatus(0, dienst);
}

/** Ein Satz fuer Menschen, kein Stacktrace und keine Rohantwort. */
function istSatz(text: string): boolean {
  const t = text.trim();
  return t.length > 0 && t.length <= 160 && !/[{}<>\n]|\bat \w|Error:/.test(t);
}
