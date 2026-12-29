import { error, json } from '@sveltejs/kit';
import { deckRuf, ladeDeckProjekte } from '#lib/server/projekte.ts';
import { offeneAufgaben } from '#lib/projektaufgaben.ts';
import type { RequestHandler } from './$types';

const SLUG = /^[a-z0-9][a-z0-9-]{0,119}$/;

async function projektId(locals: App.Locals, fetcher: typeof fetch, slug: string): Promise<number> {
  if (!locals.user) error(401, 'nicht angemeldet');
  if (!SLUG.test(slug)) error(400, 'Unbekanntes Projekt.');
  const treffer = (await ladeDeckProjekte(locals.user, fetcher)).find((p) => p.slug === slug);
  if (!treffer) error(404, 'Projekt nicht gefunden');
  return treffer.id;
}

export const GET: RequestHandler = async ({ locals, fetch, url }) => {
  const id = await projektId(locals, fetch, url.searchParams.get('slug') ?? '');
  try {
    const roh = await deckRuf(locals.user!, fetch, 'GET', `/api/projects/${id}/aufgaben`);
    return json({ projekt_id: id, ...offeneAufgaben(roh, new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Berlin' }).format(new Date())) });
  } catch (err) {
    console.warn(`Projektaufgaben nicht abrufbar: ${String(err)}`);
    error(502, 'Aufgaben gerade nicht abrufbar');
  }
};

export const POST: RequestHandler = async ({ locals, fetch, request }) => {
  const rumpf = (await request.json().catch(() => ({}))) as { slug?: unknown; aufgabe?: unknown };
  const id = await projektId(locals, fetch, String(rumpf.slug ?? ''));
  const aufgabe = String(rumpf.aufgabe ?? '');
  if (!/^[A-Za-z0-9-]{1,64}$/.test(aufgabe)) error(400, 'Unbekannte Aufgabe');
  try {
    await deckRuf(locals.user!, fetch, 'POST', `/api/projects/${id}/aufgaben/${aufgabe}/erledigt`);
    return json({ ok: true });
  } catch (err) {
    console.warn(`Abhaken gescheitert: ${String(err)}`);
    error(502, 'Abhaken gerade nicht möglich');
  }
};
