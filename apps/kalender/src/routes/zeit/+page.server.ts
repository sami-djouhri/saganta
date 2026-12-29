import { redirect } from '@sveltejs/kit';
import { kalenderBffFetch } from '#lib/kalender-bff.ts';
import { ctx, fehlerText } from '#lib/server/gewohnheiten.ts';
import { wocheAusAdresse, type Statistik } from '#lib/zeitstatistik.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals, fetch, url }) => {
  const c = ctx(locals);
  if (!c) redirect(303, '/');
  const woche = wocheAusAdresse(url.searchParams.get('woche'));
  try {
    const statistik = await kalenderBffFetch<Statistik>(
      c.base, `/api/zeit/statistik?week=${encodeURIComponent(woche)}`, c.token, fetch,
    );
    return { woche, statistik, fehler: null };
  } catch (err) {
    return { woche, statistik: null, fehler: fehlerText(err) };
  }
};
