import { KALENDER_BFF_BASE_URL } from '$app/env/private';
import { fail, redirect } from '@sveltejs/kit';
import { backendSecret, kalenderBffFetch, kalenderBffToken } from '#lib/kalender-bff.ts';
import type { PapierkorbEintrag } from '../+page.server';
import type { Actions, PageServerLoad } from './$types';

function ctx(locals: App.Locals): { base: string; token: string } | null {
  if (!locals.user || !KALENDER_BFF_BASE_URL) return null;
  return { base: KALENDER_BFF_BASE_URL, token: kalenderBffToken(locals.user, backendSecret()) };
}

export const load: PageServerLoad = async ({ locals, fetch }) => {
  const c = ctx(locals);
  if (!c) throw redirect(303, '/');
  try {
    return { eintraege: await kalenderBffFetch<PapierkorbEintrag[]>(c.base, '/api/papierkorb', c.token, fetch), fehler: null };
  } catch (err) {
    return { eintraege: [] as PapierkorbEintrag[], fehler: String(err) };
  }
};

async function mitEintrag(
  locals: App.Locals,
  fetcher: typeof fetch,
  request: Request,
  pfad: (id: number) => string,
  methode: 'POST' | 'DELETE',
) {
  const c = ctx(locals);
  if (!c) return fail(401, { error: 'nicht angemeldet' });
  const id = Number((await request.formData()).get('korbId'));
  if (!Number.isInteger(id)) return fail(400, { error: 'Eintrag fehlt.' });
  try {
    await kalenderBffFetch(c.base, pfad(id), c.token, fetcher, { method: methode });
    return { ok: true };
  } catch (err) {
    return fail(502, { error: String(err) });
  }
}

export const actions: Actions = {
  zurueck: ({ locals, fetch, request }) =>
    mitEintrag(locals, fetch, request, (id) => `/api/papierkorb/${id}/wiederherstellen`, 'POST'),
  endgueltig: ({ locals, fetch, request }) =>
    mitEintrag(locals, fetch, request, (id) => `/api/papierkorb/${id}`, 'DELETE'),
};
