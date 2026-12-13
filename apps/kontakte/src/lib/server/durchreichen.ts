import { error, json } from '@sveltejs/kit';
import { DienstFehler, dienst, dienstCtx } from './dienst';

export async function weiter(
  locals: App.Locals,
  fetcher: typeof fetch,
  pfad: string,
  init: { method?: string; json?: unknown } = {},
  status = 200,
): Promise<Response> {
  const ctx = dienstCtx(locals);
  if (!ctx) error(401, 'nicht angemeldet');
  try {
    return json(await dienst(ctx, pfad, fetcher, init), { status, headers: { 'Cache-Control': 'no-store' } });
  } catch (e) {
    if (e instanceof DienstFehler) {
      let text = e.text;
      try {
        text = String((JSON.parse(e.text) as { detail?: unknown }).detail ?? e.text);
      } catch {
        /* Klartext bleibt */
      }
      error(e.status >= 500 ? 502 : e.status, text.slice(0, 300));
    }
    error(502, 'Der Kontakte-Dienst ist gerade nicht erreichbar.');
  }
}

/** Nur diese Felder gehen an den Dienst: kein Klartext ueber diesen Weg. */
export function nurVerschluesselt(rumpf: unknown): Record<string, unknown> {
  const r = (rumpf ?? {}) as Record<string, unknown>;
  const aus: Record<string, unknown> = {};
  for (const feld of ['chiffre', 'spiegel', 'termine', 'herkunft', 'felder_stand']) if (feld in r) aus[feld] = r[feld];
  if (typeof aus.chiffre !== 'string') error(400, 'chiffre fehlt');
  return aus;
}
