import { error, json } from '@sveltejs/kit';
import { ctx, fehlerText } from '$lib/server/gewohnheiten';
import { kalenderBffFetch } from '$lib/kalender-bff';
import { alsAntwort, pruefeFrage } from '$lib/assistent';
import type { RequestHandler } from './$types';

export const POST: RequestHandler = async ({ locals, fetch, request }) => {
  const c = ctx(locals);
  if (!c) error(401, 'nicht angemeldet');
  const frage = pruefeFrage(await request.json().catch(() => null));
  if ('fehler' in frage) return json({ fehler: frage.fehler }, { status: 400 });
  try {
    const roh = await kalenderBffFetch(c.base, '/api/assistent', c.token, fetch, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ nachricht: frage.nachricht, verlauf: frage.verlauf, app: 'kalender' }),
    });
    const antwort = alsAntwort(roh);
    if (!antwort) return json({ fehler: 'Der Assistent hat keine lesbare Antwort geliefert.' }, { status: 502 });
    return json(antwort);
  } catch (err) {
    return json({ fehler: fehlerText(err) }, { status: 502 });
  }
};
