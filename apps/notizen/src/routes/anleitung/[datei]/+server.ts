import { error, redirect } from '@sveltejs/kit';
import { api } from '#lib/notizen-api.ts';
import type { NotizKurz, Notizbuch } from '#lib/types.ts';
import type { RequestHandler } from './$types';

/**
 * Feste Adresse einer gespiegelten Anleitung: `/anleitung/<datei>` führt auf
 * ihre Notiz im Buch „Anleitungen“. Die Wissen-App verlinkt Anleitungs-Treffer
 * hierher (Adapter `anleitungen` im knowledge-gateway), weil sie die Kennung
 * der Notiz nicht kennt und nicht kennen soll; legt der Abgleich
 * (`scripts/anleitungen-in-notizen.py`) eine Notiz neu an, bleibt der Link gültig.
 */
const BUCH = 'Anleitungen';

export const GET: RequestHandler = async ({ locals, params, fetch }) => {
  const user = locals.user;
  if (!user) redirect(303, '/');
  const herkunft = `anleitung:${params.datei}`;
  const buch = (await api<Notizbuch[]>(user, '/api/notizbuecher', fetch)).find((b) => b.name === BUCH);
  if (buch) {
    for (const archivierte of [false, true]) {
      // Typen ausdruecklich: TypeScript 6 schliesst sie hier sonst im Kreis (kit 3, 0d4f5e9e).
      const notizen: NotizKurz[] = await api<NotizKurz[]>(
        user,
        `/api/notizen?notizbuch_id=${buch.id}&limit=500&archivierte=${archivierte}`,
        fetch,
      );
      const treffer: NotizKurz | undefined = notizen.find((n: NotizKurz) => n.herkunft === herkunft);
      if (treffer) redirect(303, `/notiz/${treffer.id}`);
    }
  }
  error(404, `Die Anleitung „${params.datei}“ liegt nicht in den Notizen.`);
};
