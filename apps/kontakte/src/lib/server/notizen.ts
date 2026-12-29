import { NOTIZEN_API_BASE_URL, SAGANTA_BACKEND_SECRET } from '$app/env/private';
import { anschlussAus, type Anschluss } from '@saganta/notizen-anschluss';

export { type NotizKurz } from '@saganta/notizen-anschluss';

/**
 * Der Anschluss fuer diese Anfrage, oder `null`, wenn er nicht konfiguriert
 * ist. `null` ist kein Fehler: die Oberflaeche zeigt den Knopf dann nicht.
 */
export function notizAnschluss(locals: App.Locals, fetcher: typeof fetch): Anschluss | null {
  return anschlussAus({ NOTIZEN_API_BASE_URL, SAGANTA_BACKEND_SECRET }, locals.user, fetcher);
}
