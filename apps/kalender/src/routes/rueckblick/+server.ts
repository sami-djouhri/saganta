import { error, json } from '@sveltejs/kit';
import { KALENDER_BFF_BASE_URL } from '$app/env/private';
import { backendSecret, kalenderBffFetch, kalenderBffToken } from '#lib/kalender-bff.ts';
import { rueckblickMoeglich, rumpf, type Rueckblick } from '#lib/rueckblick.ts';
import type { RequestHandler } from './$types';

function heute(): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Berlin' }).format(new Date());
}

function ctx(locals: App.Locals, tag: string): { base: string; token: string } {
  if (!locals.user) error(401, 'nicht angemeldet');
  if (!KALENDER_BFF_BASE_URL) error(503, 'Kalender nicht angebunden');
  if (!rueckblickMoeglich(tag, heute())) error(400, 'Rückblick nur für heute und frühere Tage');
  return { base: KALENDER_BFF_BASE_URL, token: kalenderBffToken(locals.user, backendSecret()) };
}

export const GET: RequestHandler = async ({ locals, fetch, url }) => {
  const tag = url.searchParams.get('tag') ?? '';
  const c = ctx(locals, tag);
  try {
    const r = await kalenderBffFetch<Rueckblick | null>(c.base, `/api/reviews/${tag}`, c.token, fetch);
    return json(r ?? null);
  } catch (err) {
    console.warn(`Rückblick nicht abrufbar: ${String(err)}`);
    error(502, 'Rückblick gerade nicht abrufbar');
  }
};

export const PUT: RequestHandler = async ({ locals, fetch, url, request }) => {
  const tag = url.searchParams.get('tag') ?? '';
  const c = ctx(locals, tag);
  const eingabe = (await request.json().catch(() => ({}))) as Record<string, unknown>;
  try {
    const r = await kalenderBffFetch<Rueckblick>(c.base, `/api/reviews/${tag}`, c.token, fetch, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(rumpf(eingabe)),
    });
    return json(r);
  } catch (err) {
    console.warn(`Rückblick nicht gespeichert: ${String(err)}`);
    error(502, 'Rückblick gerade nicht speicherbar');
  }
};
