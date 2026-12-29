import { error, fail, redirect } from '@sveltejs/kit';
import { AUFGABEN_API_BASE_URL } from '$app/env/private';
import { issueBackendToken } from '@saganta/auth';
import { freigabeBasis } from '#lib/meta.ts';
import { ApiFehler, api, backendSecret } from '#lib/notizen-api.ts';
import type { Netz, Notiz, Notizbuch, Stand, StandKurz } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals, params, url, fetch }) => {
  const user = locals.user;
  if (!user) redirect(303, '/');

  try {
    // Ein angesehener früherer Stand steht in der Adresse (?stand=<id>), damit
    // die Ansicht ohne eigene Datenroute auskommt und Zurück im Browser wirkt.
    const standId = Number(url.searchParams.get('stand')) || null;
    const [notiz, notizbuecher, staende, stand, netz] = await Promise.all([
      api<Notiz>(user, `/api/notizen/${params.id}`, fetch),
      api<Notizbuch[]>(user, '/api/notizbuecher', fetch).catch(() => [] as Notizbuch[]),
      // Fehlt die Liste, fehlt nur dieser Abschnitt, nicht die Notiz.
      api<StandKurz[]>(user, `/api/notizen/${params.id}/staende`, fetch).catch(() => null),
      standId
        ? api<Stand>(user, `/api/notizen/${params.id}/staende/${standId}`, fetch).catch(() => null)
        : Promise.resolve(null),
      // Fehlt das Netz, fehlen die Verweise, nicht die Notiz.
      api<Netz>(user, `/api/notizen/${params.id}/netz`, fetch).catch(() => null),
    ]);
    // Die Basis der Kurzadressen kommt vom Server: `location` gibt es beim
    // ersten Rendern noch nicht, und ein Feld, das erst nach dem Laden seinen
    // Inhalt bekommt, sieht aus wie ein Fehler.
    return {
      notiz,
      notizbuecher,
      staende,
      stand,
      netz,
      freigabeBasis: freigabeBasis(url.origin),
      // Ohne Adresse des Aufgaben-Dienstes kein Knopf, statt eines Knopfes, der scheitert.
      kannAufgabe: Boolean(AUFGABEN_API_BASE_URL),
    };
  } catch (e) {
    if (e instanceof ApiFehler) error(e.status === 404 ? 404 : 502, e.detail);
    throw e;
  }
};

/** Kürzt die Wiederholung in jeder Aktion auf eine Zeile. */
async function mitApi<T>(
  aufruf: () => Promise<T>,
): Promise<{ ok: true } | ReturnType<typeof fail>> {
  try {
    await aufruf();
    return { ok: true };
  } catch (e) {
    if (e instanceof ApiFehler) return fail(e.status, { fehler: e.detail });
    throw e;
  }
}

export const actions: Actions = {
  speichern: async ({ locals, params, request, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    const felder = await request.formData();
    const buch = String(felder.get('notizbuch_id') ?? '');
    const basis = String(felder.get('basis') ?? '');
    const tags = String(felder.get('tags') ?? '')
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean);
    // Private Notiz: der Browser hat Titel, Text und Tags schon verschlüsselt
    // und schickt nur das Chiffrat. „offen“ macht eine private Notiz in einem
    // gemeinsamen Buch wieder lesbar (dann kommt Klartext).
    const chiffre = felder.get('chiffre');
    const inhaltFelder =
      typeof chiffre === 'string' && chiffre
        ? { chiffre }
        : {
            titel: String(felder.get('titel') ?? ''),
            inhalt: String(felder.get('inhalt') ?? ''),
            tags,
            ...(felder.get('offen') === 'true' ? { privat: false } : {}),
          };

    return mitApi(() =>
      api(user, `/api/notizen/${params.id}`, fetch, {
        method: 'PATCH',
        body: JSON.stringify({
          ...inhaltFelder,
          ...(buch ? { notizbuch_id: Number(buch) } : { notizbuch_loesen: true }),
          // Der Stand, den die Seite geladen hatte: weicht er inzwischen ab,
          // kommt 409 zurück statt eines stillen Überschreibens.
          ...(basis ? { basis_geaendert_am: basis } : {}),
        }),
      }),
    );
  },

  umschalten: async ({ locals, params, request, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    const felder = await request.formData();
    const feld = String(felder.get('feld') ?? '');
    if (feld !== 'angeheftet' && feld !== 'archiviert' && feld !== 'bis_erledigt') {
      return fail(400, { fehler: 'Unbekanntes Feld' });
    }
    const wert = String(felder.get('wert') ?? '') === 'true';
    // Lebensdauer: an = abgelegt, sobald alle verknuepften Aufgaben erledigt sind.
    const rumpf = feld === 'bis_erledigt' ? { lebensdauer: wert ? 'bis_erledigt' : 'dauerhaft' } : { [feld]: wert };
    return mitApi(() =>
      api(user, `/api/notizen/${params.id}`, fetch, {
        method: 'PATCH',
        body: JSON.stringify(rumpf),
      }),
    );
  },

  loeschen: async ({ locals, params, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    try {
      await api(user, `/api/notizen/${params.id}`, fetch, { method: 'DELETE' });
    } catch (e) {
      if (e instanceof ApiFehler) return fail(e.status, { fehler: e.detail });
      throw e;
    }
    redirect(303, '/');
  },

  verknuepfen: async ({ locals, params, request, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    const felder = await request.formData();
    return mitApi(() =>
      api(user, `/api/notizen/${params.id}/verknuepfungen`, fetch, {
        method: 'POST',
        body: JSON.stringify({
          typ: String(felder.get('typ') ?? ''),
          ref: String(felder.get('ref') ?? ''),
          label: String(felder.get('label') ?? ''),
        }),
      }),
    );
  },

  entknuepfen: async ({ locals, params, request, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    const felder = await request.formData();
    const id = Number(felder.get('id'));
    return mitApi(() =>
      api(user, `/api/notizen/${params.id}/verknuepfungen/${id}`, fetch, { method: 'DELETE' }),
    );
  },

  /**
   * Die Aufgabe selbst löschen, gefragt am X einer Aufgaben-Verknüpfung. Der
   * Aufgaben-Dienst räumt danach die Verknüpfungen in allen Notizen ab; die
   * hier wird zusätzlich direkt entfernt, damit die Seite nicht auf dessen
   * Hintergrundlauf wartet.
   */
  aufgabeLoeschen: async ({ locals, params, request, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    const basis = (AUFGABEN_API_BASE_URL ?? '').replace(/\/$/, '');
    if (!basis) return fail(503, { fehler: 'Aufgaben-Dienst nicht eingerichtet' });
    const felder = await request.formData();
    const id = Number(felder.get('id'));
    const ref = String(felder.get('ref') ?? '');
    if (!ref) return fail(400, { fehler: 'Keine Aufgabe genannt' });
    const token = issueBackendToken({ user, secret: backendSecret(), audience: 'aufgaben-api', ttlSeconds: 60 });
    const res = await fetch(`${basis}/api/aufgaben/${encodeURIComponent(ref)}`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${token}` },
    });
    // 404: die Aufgabe ist schon weg, dann bleibt nur die Verknüpfung zu lösen.
    if (!res.ok && res.status !== 404) {
      return fail(502, { fehler: `Aufgabe nicht gelöscht (Aufgaben-Dienst ${res.status})` });
    }
    try {
      await api(user, `/api/notizen/${params.id}/verknuepfungen/${id}`, fetch, { method: 'DELETE' });
    } catch (e) {
      if (!(e instanceof ApiFehler && e.status === 404)) throw e;
    }
    return { ok: true, hinweis: res.ok ? 'Aufgabe gelöscht.' : 'Die Aufgabe gab es schon nicht mehr, die Verknüpfung ist entfernt.' };
  },

  /** Diese Notiz mit einer weiteren verbinden (beidseitig). */
  verbinden: async ({ locals, params, request, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    const mit = Number((await request.formData()).get('mit'));
    if (!Number.isInteger(mit) || mit <= 0) return fail(400, { fehler: 'Keine Notiz gewählt' });
    return mitApi(() =>
      api(user, `/api/notizen/${params.id}/verbunden`, fetch, {
        method: 'POST',
        body: JSON.stringify({ mit }),
      }),
    );
  },

  entbinden: async ({ locals, params, request, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    const mit = Number((await request.formData()).get('mit'));
    return mitApi(() =>
      api(user, `/api/notizen/${params.id}/verbunden/${mit}`, fetch, { method: 'DELETE' }),
    );
  },

  /**
   * Ein `[[Titel]]` zeigt auf eine Notiz, die es nicht gibt: anlegen und hin.
   * Eine Verbindung braucht es nicht, der Verweis im Text ist die Verbindung.
   */
  neuAusVerweis: async ({ locals, request, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    const felder = await request.formData();
    const titel = String(felder.get('titel') ?? '').trim().slice(0, 300);
    const chiffre = felder.get('chiffre');
    if (!titel && !chiffre) return fail(400, { fehler: 'Kein Titel' });
    let neu: Notiz;
    try {
      neu = await api<Notiz>(user, '/api/notizen', fetch, {
        method: 'POST',
        body: JSON.stringify(typeof chiffre === 'string' && chiffre ? { chiffre } : { titel, inhalt: '' }),
      });
    } catch (e) {
      if (e instanceof ApiFehler) return fail(e.status, { fehler: e.detail });
      throw e;
    }
    redirect(303, `/notiz/${neu.id}`);
  },

  anhangHochladen: async ({ locals, params, request, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    const felder = await request.formData();
    const datei = felder.get('datei');
    if (!(datei instanceof File) || datei.size === 0) {
      return fail(400, { fehler: 'Keine Datei gewählt' });
    }
    // Die Weitergabe baut eine eigene FormData: die eingehende trägt auch die
    // Feldnamen des Formulars, das Backend erwartet genau eines namens `datei`.
    const weiter = new FormData();
    weiter.append('datei', datei, datei.name);
    // Private Notiz: die Datei ist im Browser verschlüsselt, Name und Typ
    // stehen im Chiffrat daneben.
    const meta = felder.get('meta_chiffre');
    if (typeof meta === 'string' && meta) weiter.append('meta_chiffre', meta);
    return mitApi(() =>
      api(user, `/api/notizen/${params.id}/anhaenge`, fetch, { method: 'POST', body: weiter }),
    );
  },

  anhangLoeschen: async ({ locals, params, request, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    const felder = await request.formData();
    const id = Number(felder.get('id'));
    return mitApi(() =>
      api(user, `/api/notizen/${params.id}/anhaenge/${id}`, fetch, { method: 'DELETE' }),
    );
  },

  aufgabeDazu: async ({ locals, params, request, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    const basis = (AUFGABEN_API_BASE_URL ?? '').replace(/\/$/, '');
    if (!basis) return fail(503, { fehler: 'Aufgaben-Dienst nicht eingerichtet' });
    try {
      const notiz = await api<Notiz>(user, `/api/notizen/${params.id}`, fetch);
      // Bei einer privaten Notiz kennt nur der Browser den Titel; er schickt
      // ihn mit, weil die Aufgabe ihn tragen soll (ausdrücklich gewollt).
      const mitgeschickt = String((await request.formData()).get('titel') ?? '').trim();
      const titel = (notiz.privat ? mitgeschickt : notiz.titel.trim()) || 'Aufgabe zur Notiz';
      const token = issueBackendToken({
        user,
        secret: backendSecret(),
        audience: 'aufgaben-api',
        ttlSeconds: 60,
      });
      const res = await fetch(`${basis}/api/aufgaben`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ titel: titel.slice(0, 500), notiz: `Zur Notiz „${titel}“` }),
      });
      if (!res.ok) return fail(502, { fehler: `Aufgabe nicht angelegt (Aufgaben-Dienst ${res.status})` });
      const aufgabe = (await res.json()) as { id: string; titel: string };
      await api(user, `/api/notizen/${params.id}/verknuepfungen`, fetch, {
        method: 'POST',
        body: JSON.stringify({ typ: 'aufgabe', ref: aufgabe.id, label: aufgabe.titel }),
      });
      return { ok: true, hinweis: `Aufgabe „${aufgabe.titel}“ angelegt und verbunden.` };
    } catch (e) {
      if (e instanceof ApiFehler) return fail(e.status, { fehler: e.detail });
      throw e;
    }
  },

  standWiederherstellen: async ({ locals, params, request, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    const id = Number((await request.formData()).get('id'));
    if (!id) return fail(400, { fehler: 'Kein Stand gewählt' });
    try {
      await api(user, `/api/notizen/${params.id}/staende/${id}/wiederherstellen`, fetch, {
        method: 'POST',
      });
    } catch (e) {
      if (e instanceof ApiFehler) return fail(e.status, { fehler: e.detail });
      throw e;
    }
    // Zurück auf die Notiz ohne ?stand: der eben zurückgeholte Stand ist jetzt der aktuelle.
    redirect(303, `/notiz/${params.id}`);
  },

  freigabeWiderrufen: async ({ locals, request, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    const felder = await request.formData();
    const id = Number(felder.get('id'));
    return mitApi(() => api(user, `/api/freigaben/${id}`, fetch, { method: 'DELETE' }));
  },

  /** Eine nicht mehr abrufbare Freigabe aus der Liste nehmen. */
  freigabeEntfernen: async ({ locals, request, fetch }) => {
    const user = locals.user;
    if (!user) return fail(401, { fehler: 'Nicht angemeldet' });
    const id = Number((await request.formData()).get('id'));
    return mitApi(() => api(user, `/api/freigaben/${id}/eintrag`, fetch, { method: 'DELETE' }));
  },
};
