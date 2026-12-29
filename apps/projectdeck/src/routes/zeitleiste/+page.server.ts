import { api } from '#lib/projectdeck-api.ts';
import type { Lage } from '#lib/types.ts';
import type { PageServerLoad } from './$types';

// Die Zeitleiste ueber alle Projekte, wie der Reiter Zeitleiste der App (0.19.0).
export const load: PageServerLoad = async ({ locals, fetch }) => {
  if (!locals.user) return { lage: null as Lage | null };
  return { lage: await api<Lage>(locals.user, '/api/lage?tage=42', fetch).catch(() => null) };
};
