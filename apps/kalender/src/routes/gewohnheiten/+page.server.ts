import { redirect } from '@sveltejs/kit';
import { ctx, gewohnheitAktionen, gewohnheitenLaden } from '$lib/server/gewohnheiten';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals, fetch }) => {
  const c = ctx(locals);
  if (!c) redirect(303, '/');
  const { gewohnheiten, fehler } = await gewohnheitenLaden(c, fetch);
  return { gewohnheiten: gewohnheiten.filter((g) => g.category !== 'lernen'), fehler };
};

export const actions: Actions = { ...gewohnheitAktionen };
