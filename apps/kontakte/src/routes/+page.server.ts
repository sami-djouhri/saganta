import { fail, redirect } from '@sveltejs/kit';
import type { Anstehend, Kontakt } from '#lib/typen.ts';
import { rufnummerVergleichbar, zusammen } from '#lib/dubletten.ts';
import { lesen, schonDa } from '#lib/vcard.ts';
import { FELDER_STAND } from '#lib/mehrfach.ts';
import { idsAusFeld } from '#lib/auswahl.ts';
import { dienst, dienstCtx, ursache } from '#lib/server/dienst.ts';
import type { Actions, PageServerLoad } from './$types';

// Suche und Gruppenfilter leben im Browser: eine Sicht auf dieselbe Liste,
// die bei einem Haushalt in die Hunderte, nicht in die Tausende geht.
export const load: PageServerLoad = async ({ locals, fetch }) => {
  const ctx = dienstCtx(locals);
  const leer = {
    kontakte: [] as Kontakt[],
    anstehend: [] as Anstehend[],
    gruppen: [] as string[],
    kalenderAktuell: true,
    fehler: null as string | null,
  };
  if (!ctx) return { ...leer, fehler: 'Der Kontakte-Dienst ist nicht eingerichtet.' };
  try {
    const [liste, anstehend, gruppen] = await Promise.all([
      dienst<{ kontakte: Kontakt[]; kalender_aktuell: boolean }>(ctx, '/api/kontakte', fetch),
      dienst<Anstehend[]>(ctx, '/api/anstehend?tage=30', fetch),
      dienst<string[]>(ctx, '/api/gruppen', fetch),
    ]);
    return { ...leer, kontakte: liste.kontakte, kalenderAktuell: liste.kalender_aktuell, anstehend, gruppen };
  } catch (err) {
    return { ...leer, fehler: ursache(err) };
  }
};

export const actions: Actions = {
  /** Erstbestand aus dem Kalender uebernehmen (idempotent am Dienst). */
  umzug: async ({ locals, fetch }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    try {
      const erg = await dienst<{ gefunden: number; uebernommen: number; schon_da: number }>(
        ctx, '/api/umzug/kalender', fetch, { method: 'POST' });
      return { umzug: erg };
    } catch (err) {
      return fail(502, { fehler: ursache(err) });
    }
  },

  /**
   * Zwei OFFENE Kontakte zusammenführen, dieselbe Regel wie in der App
   * (`$lib/dubletten`). Ist einer verschlüsselt, geschieht es im Browser
   * (`+page.svelte`), denn nur der kann ihn lesen; hier wird dann abgelehnt,
   * statt ein privates Feld im Klartext zu speichern.
   */
  zusammenfuehren: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const fd = await request.formData();
    const behaltenId = String(fd.get('behalten') ?? '');
    const wegId = String(fd.get('weg') ?? '');
    if (!behaltenId || !wegId || behaltenId === wegId) return fail(400, { fehler: 'Welche zwei Kontakte?' });
    try {
      const [behalten, weg] = await Promise.all([
        dienst<Kontakt>(ctx, `/api/kontakte/${encodeURIComponent(behaltenId)}`, fetch),
        dienst<Kontakt>(ctx, `/api/kontakte/${encodeURIComponent(wegId)}`, fetch),
      ]);
      if (behalten.privat || weg.privat) {
        return fail(409, { fehler: 'Einer der beiden ist verschlüsselt. Bitte oben entsperren, dann geht es im Browser.' });
      }
      const { entwurf, termine } = zusammen(behalten, weg);
      await dienst(ctx, `/api/kontakte/${encodeURIComponent(behaltenId)}`, fetch, {
        method: 'PATCH',
        json: { ...entwurf, termine, felder_stand: FELDER_STAND },
      });
      await dienst(ctx, `/api/kontakte/${encodeURIComponent(wegId)}`, fetch, { method: 'DELETE' });
      return { zusammengefuehrt: entwurf.name };
    } catch (err) {
      return fail(502, { fehler: ursache(err) });
    }
  },

  /** vCard-Datei einlesen, offen gespeichert; entsperrt liest der Browser selbst ein (verschlüsselt). */
  vcardEinlesen: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const datei = (await request.formData()).get('datei');
    if (!(datei instanceof File) || datei.size === 0) return fail(400, { fehler: 'Keine Datei gewählt.' });
    if (datei.size > 5_000_000) return fail(413, { fehler: 'Die Datei ist größer als 5 MB.' });
    const neu = lesen(await datei.text());
    if (neu.length === 0) return fail(400, { fehler: 'In der Datei steht kein Kontakt.' });
    try {
      const liste = await dienst<{ kontakte: Kontakt[] }>(ctx, '/api/kontakte', fetch);
      const bekannt = liste.kontakte.filter((k) => !k.privat);
      let angelegt = 0;
      for (const e of neu) {
        if (schonDa(bekannt, e, rufnummerVergleichbar)) continue;
        await dienst(ctx, '/api/kontakte', fetch, { method: 'POST', json: { ...e, felder_stand: FELDER_STAND } });
        bekannt.push({ ...e } as unknown as Kontakt);
        angelegt++;
      }
      return { eingelesen: { angelegt, uebersprungen: neu.length - angelegt } };
    } catch (err) {
      return fail(502, { fehler: ursache(err) });
    }
  },

  /** Mehrere Kontakte in den Papierkorb (30 Tage), ein Zug am Dienst. Gesperrte gehen mit: dafür braucht es keinen Klartext. */
  inPapierkorb: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const ids = idsAusFeld((await request.formData()).get('ids'));
    if (ids.length === 0) return fail(400, { fehler: 'Kein Kontakt gewählt.' });
    if (ids.length > 500) return fail(400, { fehler: 'Höchstens 500 Kontakte auf einmal.' });
    try {
      const erg = await dienst<{ ids: string[] }>(ctx, '/api/papierkorb/sammel', fetch, { method: 'POST', json: { ids } });
      return { verschoben: erg.ids };
    } catch (err) {
      return fail(502, { fehler: ursache(err) });
    }
  },

  /** Rückgängig für `inPapierkorb`: dieselben Kennungen wieder heraus. */
  zurueckholen: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const ids = idsAusFeld((await request.formData()).get('ids'));
    if (ids.length === 0 || ids.length > 500) return fail(400, { fehler: 'Keine Auswahl zum Zurückholen.' });
    try {
      const erg = await dienst<{ ids: string[] }>(ctx, '/api/papierkorb/sammel/wiederherstellen', fetch, {
        method: 'POST',
        json: { ids },
      });
      return { zurueckgeholt: erg.ids.length };
    } catch (err) {
      return fail(502, { fehler: ursache(err) });
    }
  },

  abgleich: async ({ locals, fetch }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    try {
      await dienst(ctx, '/api/abgleich', fetch, { method: 'POST' });
    } catch (err) {
      return fail(502, { fehler: ursache(err) });
    }
    redirect(303, '/');
  },
};
