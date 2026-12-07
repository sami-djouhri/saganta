import { env } from '$env/dynamic/private';
import { anschlussAus, type Anschluss } from '@saganta/notizen-anschluss';

export { type NotizKurz } from '@saganta/notizen-anschluss';

/**
 * Der Anschluss fuer diese Anfrage, oder `null`, wenn er nicht konfiguriert
 * ist. `null` ist kein Fehler: die Oberflaeche zeigt den Knopf dann nicht.
 */
export function notizAnschluss(locals: App.Locals, fetcher: typeof fetch): Anschluss | null {
  return anschlussAus(env, locals.user, fetcher);
}
