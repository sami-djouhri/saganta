import { error, fail, redirect } from '@sveltejs/kit';
import { engineFuer } from '$lib/server/engine';
import { neueQuelleAus, quelleAenderungAus, quellenOrdnen, type Quelle } from '$lib/einstellungen';
import type { Actions, PageServerLoad } from './$types';

// Quellen der Engine, nur für Konten in LESER_ADMIN_SUBS (die Engine prüft
// das selbst und antwortet sonst 403). Dieselben Feeds lesen auch Herb,
// Gartiko und der PARTEI-Bot; eine Änderung hier gilt für alle.

export const load: PageServerLoad = async ({ locals, fetch }) => {
  if (!locals.user) redirect(303, '/login');
  const engine = engineFuer(locals.user, fetch);
  if (!engine) error(503, 'NACHRICHTEN_API_BASE_URL ist nicht gesetzt.');
  const ich = await engine<{ admin: boolean }>('/api/leser/ich');
  if (!ich.admin) error(403, 'Nur für die Verwaltung.');
  const r = await engine<{ feeds: Quelle[]; empty_count: number; stale_count: number }>('/api/leser/admin/feeds');
  return { quellen: quellenOrdnen(r.feeds), leer: r.empty_count, verstummt: r.stale_count };
};

export const actions: Actions = {
  aendern: async ({ locals, fetch, request }) => {
    const engine = engineFuer(locals.user, fetch);
    if (!engine) return fail(401, { fehler: 'nicht angemeldet' });
    const r = quelleAenderungAus(await request.formData());
    if ('fehler' in r) return fail(400, { fehler: r.fehler });
    try {
      await engine(`/api/leser/admin/feeds/${r.id}`, { method: 'PATCH', body: JSON.stringify(r.rumpf) });
      return { ok: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },
  anlegen: async ({ locals, fetch, request }) => {
    const engine = engineFuer(locals.user, fetch);
    if (!engine) return fail(401, { fehler: 'nicht angemeldet' });
    const r = neueQuelleAus(await request.formData());
    if ('fehler' in r) return fail(400, { fehler: r.fehler, neu: true });
    try {
      await engine('/api/leser/admin/feeds', { method: 'POST', body: JSON.stringify(r.rumpf) });
      return { angelegt: true };
    } catch (err) {
      return fail(502, { fehler: String(err), neu: true });
    }
  },
};
