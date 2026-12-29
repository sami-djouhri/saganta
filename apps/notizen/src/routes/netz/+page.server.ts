import { error, redirect } from '@sveltejs/kit';
import { ApiFehler, api } from '#lib/notizen-api.ts';
import type { GesamtNetz, Notizbuch } from '#lib/types.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals, url, fetch }) => {
  const user = locals.user;
  if (!user) redirect(303, '/');
  const archivierte = url.searchParams.get('archiv') === '1';
  try {
    const [netz, notizbuecher] = await Promise.all([
      api<GesamtNetz>(user, `/api/notizen/netz?archivierte=${archivierte}`, fetch),
      api<Notizbuch[]>(user, '/api/notizbuecher', fetch),
    ]);
    const fokus = Number(url.searchParams.get('fokus')) || null;
    // Wer aus einer Notiz kommt, sieht zuerst ihre Umgebung (zwei Schritte),
    // das ganze Netz ist einen Tipp entfernt.
    const tiefeRoh = url.searchParams.get('tiefe');
    const tiefe = tiefeRoh === null ? (fokus ? 2 : 0) : Math.min(2, Math.max(0, Number(tiefeRoh) || 0));
    return { netz, notizbuecher, archivierte, fokus, tiefe };
  } catch (e) {
    if (e instanceof ApiFehler) error(502, 'Das Netz ließ sich gerade nicht laden.');
    throw e;
  }
};
