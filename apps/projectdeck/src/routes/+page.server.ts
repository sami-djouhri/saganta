import { api } from '#lib/projectdeck-api.ts';
import type { Finding, Lage } from '#lib/types.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals, fetch }) => {
  if (!locals.user) return { lage: null as Lage | null, befunde: [] as Finding[], befundeFehlen: false };
  const u = locals.user;
  const [lage, befunde] = await Promise.all([
    api<Lage>(u, '/api/lage?tage=42', fetch).catch(() => null),
    api<Finding[]>(u, '/api/findings', fetch).then(
      (b) => ({ b, fehlt: false }),
      () => ({ b: [] as Finding[], fehlt: true }),
    ),
  ]);
  return { lage, befunde: befunde.b, befundeFehlen: befunde.fehlt };
};
