import { fail, redirect } from '@sveltejs/kit';
import { engineFuer, leserFuer } from '#lib/server/engine.ts';
import { profilPatchAus, type ProfilVoll } from '#lib/einstellungen.ts';
import type { Actions, PageServerLoad } from './$types';

// Themen und Briefing-Zeiten je Konto, am Profil in saganta-news-api
// (`/api/leser/profil`). Ob das Konto Quellen verwalten darf, weiß die Engine,
// der die Quellen gehören.

export const load: PageServerLoad = async ({ locals, fetch }) => {
  if (!locals.user) redirect(303, '/login');
  const leser = leserFuer(locals.user, fetch);
  if (!leser) return { profil: null, admin: false, fehler: 'NEWS_API_BASE_URL ist nicht gesetzt.' };
  const engine = engineFuer(locals.user, fetch);
  // Fällt die Engine aus, bleiben die Einstellungen bedienbar; nur der Link
  // zu den Quellen fehlt dann.
  const admin = engine
    ? engine<{ admin: boolean }>('/api/leser/ich').then((r) => r.admin, () => false)
    : Promise.resolve(false);
  try {
    const [profil, istAdmin] = await Promise.all([leser<ProfilVoll>('/api/leser/profil'), admin]);
    return { profil, admin: istAdmin, fehler: '' };
  } catch (err) {
    return { profil: null, admin: false, fehler: String(err) };
  }
};

export const actions: Actions = {
  speichern: async ({ locals, fetch, request }) => {
    const leser = leserFuer(locals.user, fetch);
    if (!leser) return fail(401, { fehler: 'nicht angemeldet' });
    const form = await request.formData();
    let themenIds: string[];
    try {
      themenIds = Object.keys((await leser<ProfilVoll>('/api/leser/profil')).themen_namen);
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
    const r = profilPatchAus(form, themenIds);
    if ('fehler' in r) return fail(400, { fehler: r.fehler });
    try {
      await leser('/api/leser/profil', { method: 'PATCH', body: JSON.stringify(r.patch) });
      return { gespeichert: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },
  zuruecksetzen: async ({ locals, fetch }) => {
    const leser = leserFuer(locals.user, fetch);
    if (!leser) return fail(401, { fehler: 'nicht angemeldet' });
    try {
      await leser('/api/leser/profil', {
        method: 'PATCH',
        body: JSON.stringify({ gewichte_zuruecksetzen: true }),
      });
      return { zurueckgesetzt: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },
};
