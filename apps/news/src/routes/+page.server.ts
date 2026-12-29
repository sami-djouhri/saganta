import { NEWS_API_BASE_URL } from '$app/env/private';
import { fail } from '@sveltejs/kit';
import { backendSecret, newsApiFetch, newsApiToken } from '#lib/news-api.ts';
import {
  engineAbfrage,
  filterAus,
  type LeserArtikel,
  type LeserProfil,
  type LeserStory,
} from '#lib/ansicht.ts';
import type { Actions, PageServerLoad } from './$types';

function engineUrl(): string {
  return NEWS_API_BASE_URL ?? '';
}

export const load: PageServerLoad = async ({ locals, fetch, url }) => {
  let fehler = '';
  let profil: LeserProfil | null = null;
  let stories: LeserStory[] = [];
  let artikel: LeserArtikel[] = [];
  let gesamt = 0;

  const basis = engineUrl();
  if (!locals.user || !basis) {
    if (locals.user) fehler = 'NEWS_API_BASE_URL ist nicht gesetzt.';
    return { filter: filterAus(url.searchParams, []), profil, stories, artikel, gesamt, fehler };
  }

  const token = newsApiToken(locals.user, backendSecret());
  try {
    profil = await newsApiFetch<LeserProfil>(basis, '/api/leser/profil', token, fetch);
  } catch (err) {
    fehler = String(err);
  }
  const filter = filterAus(url.searchParams, Object.keys(profil?.themen_namen ?? {}));
  if (!fehler) {
    try {
      if (filter.ansicht === 'stories') {
        const r = await newsApiFetch<{ stories: LeserStory[]; gesamt: number }>(
          basis, engineAbfrage(filter), token, fetch,
        );
        stories = r.stories;
        gesamt = r.gesamt;
      } else {
        const r = await newsApiFetch<{ artikel: LeserArtikel[]; gesamt: number }>(
          basis, engineAbfrage(filter), token, fetch,
        );
        artikel = r.artikel;
        gesamt = r.gesamt;
      }
    } catch (err) {
      fehler = String(err);
    }
  }
  return { filter, profil, stories, artikel, gesamt, fehler };
};

/** Gelesen, gemerkt oder Daumen für genau dieses Konto (der `sub` kommt in der
 *  Engine aus dem Token, nie aus dem Formular). */
async function zustand(locals: App.Locals, fetcher: typeof fetch, formData: FormData) {
  const basis = engineUrl();
  if (!locals.user || !basis) return fail(401, { error: 'nicht angemeldet' });
  const art = formData.get('art');
  const id = Number(formData.get('id'));
  if ((art !== 'stories' && art !== 'artikel') || !Number.isInteger(id)) {
    return fail(400, { error: 'ungültiges Ziel' });
  }
  const feld = formData.get('feld');
  const wert = String(formData.get('wert') ?? '');
  let rumpf: Record<string, boolean | number>;
  if (feld === 'gelesen' || feld === 'gemerkt') rumpf = { [feld]: wert === 'true' };
  else if (feld === 'daumen' && ['-1', '0', '1'].includes(wert)) rumpf = { daumen: Number(wert) };
  else return fail(400, { error: 'ungültiges Feld' });

  const token = newsApiToken(locals.user, backendSecret());
  try {
    await newsApiFetch(basis, `/api/leser/${art}/${id}/zustand`, token, fetcher, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(rumpf),
    });
    return { ok: true };
  } catch (err) {
    return fail(502, { error: String(err) });
  }
}

export const actions: Actions = {
  zustand: async ({ locals, fetch, request }) => zustand(locals, fetch, await request.formData()),
};
