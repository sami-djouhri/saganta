/**
 * Die Aktionen der Aufgaben-App, einmal fuer alle vier Seiten.
 *
 * SvelteKit verlangt `actions` je `+page.server.ts`. Ohne ein geteiltes Modul
 * waere derselbe Block viermal kopiert, und beim naechsten Feld haette eine der
 * Kopien es nicht. Jede Seite exportiert `actions = aufgabenAktionen`.
 */
import { fail, type Actions } from '@sveltejs/kit';
import { notizDazuAusFormular } from '@saganta/notizen-anschluss';
import { bffCtx, bffFetch, type Planung } from '#lib/aufgaben-bff.ts';
import { unteraufgabenNach } from '#lib/ordnen.ts';
import { weitereAus, zuordnungAus } from '#lib/zuordnung.ts';
import { woAus } from '#lib/wo.ts';
import { wiedervorlageFelder } from '#lib/warten.ts';
import {
  alsPlanung,
  dienstCtx,
  alsAufgabe,
  dienstFetch,
  energieZumDienst,
  naechsterSchrittSetzen,
  type DienstAufgabe,
  type DienstPlan,
} from '#lib/server/aufgaben-dienst.ts';
import { notizAnschluss } from '#lib/server/notizen.ts';

/**
 * Prioritaet in drei Worten (Festlegung fuer den Aufgaben-Dienst). Ein altes
 * Formular mit „dringend" wird zu „hoch", statt am Dienst mit 422 zu scheitern.
 */
function prioritaet(fd: FormData): 'hoch' | 'mittel' | 'niedrig' {
  const wert = String(fd.get('prioritaet') ?? 'mittel');
  if (wert === 'dringend' || wert === 'hoch') return 'hoch';
  return wert === 'niedrig' ? 'niedrig' : 'mittel';
}

/** Leere Formularwerte werden zu `null`, nicht zu `""`. */
function optional(fd: FormData, feld: string): string | null {
  const wert = String(fd.get(feld) ?? '').trim();
  return wert || null;
}

const DATUM = /^\d{4}-\d{2}-\d{2}$/;
const ZEITPUNKT = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/;

const TAGESZEITEN = ['morgens', 'mittags', 'nachmittags', 'abends'];

function wannFelder(fd: FormData): { tageszeit: string | null; zeitfenster?: unknown } | { fehler: string } {
  const tz = optional(fd, 'tageszeit');
  const tageszeit = tz && TAGESZEITEN.includes(tz) ? tz : null;
  if (String(fd.get('fenster_mehrere') ?? '') === '1') return { tageszeit };
  const tage = [...new Set(fd.getAll('fenster_tag').map(Number))].filter((t) => t >= 0 && t <= 6).sort();
  const von = optional(fd, 'fenster_von');
  const bis = optional(fd, 'fenster_bis');
  if (tage.length === 0 && !von && !bis) return { tageszeit, zeitfenster: null };
  const fenster = {
    tage: tage.length ? tage : [0, 1, 2, 3, 4, 5, 6],
    von: von ?? '00:00',
    bis: bis ?? '23:59',
  };
  if (fenster.bis <= fenster.von) return { fehler: 'Zeitfenster: „bis“ muss nach „von“ liegen.' };
  return { tageszeit, zeitfenster: [fenster] };
}

/** Ein Eintrag aus `GET /api/papierkorb` des Aufgaben-Dienstes. */
export interface PapierkorbEintrag {
  id: number;
  art: string;
  alte_id: string;
  titel: string;
  geloescht_am: string;
  endgueltig_am: string;
}

export const aufgabenAktionen: Actions = {
  planen: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const fd = await request.formData();
    const datum = String(fd.get('datum') ?? '').trim();
    const festlegen = String(fd.get('festlegen') ?? '') === 'true';
    if (!/^\d{4}-\d{2}-\d{2}$/.test(datum)) return fail(400, { fehler: 'Datum fehlt' });
    const nur = festlegen && fd.get('auswahl') ? fd.getAll('nur').map(String).filter(Boolean) : null;
    if (nur && nur.length === 0) return fail(400, { fehler: 'Nichts gewählt.' });
    try {
      const plan = await dienstFetch<DienstPlan>(ctx, '/api/planen', fetch, {
        method: 'POST',
        json: nur ? { datum, festlegen, nur } : { datum, festlegen },
      });
      return { plan: alsPlanung(plan) as Planung, festgelegt: festlegen };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },

  anlegen: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const fd = await request.formData();
    // Ohne JavaScript bleibt das gelesene `titel` leer, dann gilt die ganze Zeile.
    const titel = (String(fd.get('titel') ?? '').trim() || String(fd.get('eingabe') ?? '').trim()).slice(0, 500);
    if (!titel) return fail(400, { fehler: 'Ein Titel fehlt.' });
    const koerper: Record<string, unknown> = { titel, prioritaet: prioritaet(fd) };
    const faellig = optional(fd, 'faellig');
    if (faellig) koerper.faellig = faellig;
    const dauer = optional(fd, 'dauer');
    if (dauer) koerper.dauer_min = Number(dauer);
    const zuordnung = zuordnungAus(optional(fd, 'zuordnung'));
    if (!zuordnung) return fail(400, { fehler: 'Unbekannte Zuordnung.' });
    if (zuordnung.projekt) koerper.projekt = zuordnung.projekt;
    if (zuordnung.liste_id) koerper.liste_id = zuordnung.liste_id;
    // Uhrzeit aus der Schnelleingabe („morgen 9 Uhr“), nur zusammen mit der Frist.
    const start = optional(fd, 'start');
    const ende = optional(fd, 'ende');
    if (start && ende && faellig) {
      if (!ZEITPUNKT.test(start) || !ZEITPUNKT.test(ende)) return fail(400, { fehler: 'Uhrzeit unlesbar.' });
      koerper.start = start;
      koerper.ende = ende;
    }
    try {
      await dienstFetch(ctx, '/api/aufgaben', fetch, { method: 'POST', json: koerper });
      return { angelegt: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },

  umschalten: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '');
    if (!id) return fail(400, { fehler: 'id fehlt' });
    const erledigt = String(fd.get('erledigt') ?? '') === 'true';
    try {
      await dienstFetch(ctx, `/api/aufgaben/${encodeURIComponent(id)}/${erledigt ? 'offen' : 'erledigt'}`, fetch, {
        method: 'POST',
      });
      return { ok: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },

  setzen: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '');
    if (!id) return fail(400, { fehler: 'id fehlt' });
    const json: Record<string, unknown> = {};
    if (fd.has('prioritaet')) json.prioritaet = prioritaet(fd);
    if (fd.has('faellig')) {
      const f = optional(fd, 'faellig');
      if (f && !DATUM.test(f)) return fail(400, { fehler: 'Datum unlesbar.' });
      json.faellig = f;
    }
    if (Object.keys(json).length === 0) return fail(400, { fehler: 'Nichts zu ändern.' });
    try {
      await dienstFetch(ctx, `/api/aufgaben/${encodeURIComponent(id)}`, fetch, { method: 'PUT', json });
      return { gespeichert: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },

  fokusErledigt: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '');
    if (!id) return fail(400, { fehler: 'id fehlt' });
    const minuten = Number(fd.get('dauer_min') ?? '');
    const pfad = `/api/aufgaben/${encodeURIComponent(id)}`;
    try {
      if (Number.isInteger(minuten) && minuten >= 1 && minuten <= 1440) {
        await dienstFetch(ctx, pfad, fetch, { method: 'PUT', json: { dauer_min: minuten } });
      }
      await dienstFetch(ctx, `${pfad}/erledigt`, fetch, { method: 'POST' });
      return { ok: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },

  speichern: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '');
    const titel = String(fd.get('titel') ?? '').trim();
    if (!id) return fail(400, { fehler: 'id fehlt' });
    if (!titel) return fail(400, { fehler: 'Ein Titel fehlt.' });
    const dauer = optional(fd, 'dauer');
    const turnus = optional(fd, 'turnus');
    const turnusTage = turnus ? Number(turnus) : null;
    if (turnusTage !== null && !(Number.isInteger(turnusTage) && turnusTage >= 1 && turnusTage <= 730))
      return fail(400, { fehler: 'Wiederholen: ganze Tage zwischen 1 und 730.' });
    const wann = wannFelder(fd);
    if ('fehler' in wann) return fail(400, { fehler: wann.fehler });
    const woFelder = woAus(optional(fd, 'wo'), optional(fd, 'ort_name'));
    if ('fehler' in woFelder) return fail(400, { fehler: woFelder.fehler });
    // Plantag: ein geaenderter Tag nimmt die alte Uhrzeit mit weg, sie galt
    // fuer den alten Tag (wie beim Verschieben, nur ohne Zaehler: das hier ist
    // Planen, nicht Schieben).
    const tag = optional(fd, 'tag');
    const tagFelder = tag !== optional(fd, 'tag_alt') ? { tag, start: null, ende: null } : {};
    // Zuordnung nur bei einer Aenderung schicken: fehlt die Projektliste (ProjectDeck
    // nicht erreichbar), zeigt die Auswahl „nicht zugeordnet", und ein blindes `null`
    // loeste die Aufgabe beim Speichern aus ihrem Projekt. Bei einer Aenderung
    // gehen Projekt UND Liste mit, sonst bliebe das alte stehen (422 am Dienst).
    const wert = optional(fd, 'zuordnung');
    const zuordnung = zuordnungAus(wert);
    if (!zuordnung) return fail(400, { fehler: 'Unbekannte Zuordnung.' });
    const zuordnungFelder = wert !== optional(fd, 'zuordnung_alt') ? zuordnung : {};
    const weitere = weitereAus(
      fd.getAll('weitere_projekt').map(String),
      optional(fd, 'weitere_alt'),
      zuordnung.projekt,
    );
    if ('fehler' in weitere) return fail(400, { fehler: weitere.fehler });
    try {
      await dienstFetch(ctx, `/api/aufgaben/${encodeURIComponent(id)}`, fetch, {
        method: 'PUT',
        // Leeres Feld heisst hier ausdruecklich „entfernen", deshalb `null`
        // statt Auslassen: ein weggelassenes Feld laesst den alten Wert stehen.
        json: {
          titel,
          notiz: optional(fd, 'beschreibung'),
          prioritaet: prioritaet(fd),
          faellig: optional(fd, 'faellig'),
          dauer_min: dauer ? Number(dauer) : null,
          energie: energieZumDienst(optional(fd, 'energie')),
          turnus_tage: turnusTage,
          ...woFelder,
          ...wann,
          ...tagFelder,
          ...zuordnungFelder,
          ...weitere,
        },
      });
      return { gespeichert: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },

  unteraufgabe: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '');
    const art = String(fd.get('art') ?? '');
    if (!id) return fail(400, { fehler: 'id fehlt' });
    const griff =
      art === 'anlegen'
        ? ({ art, text: String(fd.get('text') ?? '') } as const)
        : art === 'umschalten' || art === 'entfernen'
          ? ({ art, index: Number(fd.get('index')) } as const)
          : null;
    if (!griff || ('index' in griff && !Number.isInteger(griff.index))) {
      return fail(400, { fehler: 'Unbekannter Griff an der Checkliste.' });
    }
    try {
      const frisch = await dienstFetch<DienstAufgabe>(ctx, `/api/aufgaben/${encodeURIComponent(id)}`, fetch);
      await dienstFetch(ctx, `/api/aufgaben/${encodeURIComponent(id)}`, fetch, {
        method: 'PUT',
        json: { unteraufgaben: unteraufgabenNach(frisch.unteraufgaben, griff) },
      });
      return { gespeichert: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },

  /**
   * Verschieben ueber den eigenen Weg des Dienstes, nicht ueber ein stilles
   * Aendern des Tages. Der Unterschied ist der Zaehler: daraus entsteht
   * „bleibt liegen". Wer den Tag direkt setzt, verschiebt beliebig oft, ohne
   * dass es je auffaellt.
   */
  verschieben: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '');
    const datum = String(fd.get('datum') ?? '').trim();
    if (!id) return fail(400, { fehler: 'id fehlt' });
    if (!/^\d{4}-\d{2}-\d{2}$/.test(datum)) return fail(400, { fehler: 'Datum fehlt' });
    try {
      await dienstFetch(ctx, `/api/aufgaben/${encodeURIComponent(id)}/verschieben`, fetch, {
        method: 'POST',
        json: { tag: datum },
      });
      return { verschoben: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },

  wiedervorlage: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '');
    if (!id) return fail(400, { fehler: 'id fehlt' });
    const felder = wiedervorlageFelder(String(fd.get('bis') ?? ''));
    if ('fehler' in felder) return fail(400, { fehler: felder.fehler });
    try {
      await dienstFetch(ctx, `/api/aufgaben/${encodeURIComponent(id)}`, fetch, { method: 'PUT', json: felder });
      return { gespeichert: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },

  /**
   * Die Aufgabe wird der naechste Schritt ihres Projekts (Zuhause). Titel und
   * Projekt kommen aus dem Dienst, nicht aus dem Formular.
   */
  naechsterSchritt: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx || !locals.user) return fail(401, { fehler: 'nicht angemeldet' });
    const id = String((await request.formData()).get('id') ?? '');
    if (!id) return fail(400, { fehler: 'id fehlt' });
    try {
      const a = alsAufgabe(await dienstFetch<DienstAufgabe>(ctx, `/api/aufgaben/${encodeURIComponent(id)}`, fetch));
      if (!a.project_id) return fail(400, { fehler: 'Die Aufgabe hat kein Projekt.' });
      const projekt = await naechsterSchrittSetzen(locals.user, fetch, a.project_id, a.title);
      return { naechsterSchritt: projekt };
    } catch (err) {
      return fail(502, { fehler: String(err instanceof Error ? err.message : err) });
    }
  },

  loeschen: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '');
    if (!id) return fail(400, { fehler: 'id fehlt' });
    try {
      await dienstFetch(ctx, `/api/aufgaben/${encodeURIComponent(id)}`, fetch, { method: 'DELETE' });
      const korb = await dienstFetch<PapierkorbEintrag[]>(ctx, '/api/papierkorb', fetch).catch(() => []);
      const eintrag = korb.find((k) => k.alte_id === id);
      return { geloescht: true, korbId: eintrag?.id ?? null, korbTitel: eintrag?.titel ?? '' };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },

  /** Aus dem Papierkorb zurueckholen (Leiste und Seite /papierkorb). */
  wiederherstellen: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const korbId = Number((await request.formData()).get('korbId'));
    if (!Number.isInteger(korbId)) return fail(400, { fehler: 'Eintrag fehlt' });
    try {
      await dienstFetch(ctx, `/api/papierkorb/${korbId}/wiederherstellen`, fetch, { method: 'POST' });
      return { wiederhergestellt: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },

  endgueltig: async ({ locals, fetch, request }) => {
    const ctx = dienstCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const korbId = Number((await request.formData()).get('korbId'));
    if (!Number.isInteger(korbId)) return fail(400, { fehler: 'Eintrag fehlt' });
    try {
      await dienstFetch(ctx, `/api/papierkorb/${korbId}`, fetch, { method: 'DELETE' });
      return { endgueltig: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },

  /**
   * Notiz zur Aufgabe: neu anlegen oder eine vorhandene anhaengen.
   *
   * **Eine Aktion, nicht zwei.** Beides endet in derselben Verknuepfung,
   * und die Unterscheidung trifft `notizDazuAusFormular` am Feld `notiz`.
   * Zwei Aktionen hiessen zwei Fehlerbilder und zwei Stellen, an denen beim
   * naechsten Feld eine vergessen wird.
   */
  notizDazu: async ({ locals, fetch, request }) => {
    if (!locals.user) return fail(401, { fehler: 'nicht angemeldet' });
    const erg = await notizDazuAusFormular(
      await request.formData(),
      notizAnschluss(locals, fetch),
    );
    if (!erg.ok) return fail(400, { notizFehler: erg.fehler });
    return { notiz: erg.notiz };
  },

  zielAnlegen: async ({ locals, fetch, request }) => {
    const ctx = bffCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const fd = await request.formData();
    const titel = String(fd.get('titel') ?? '').trim();
    const datum = String(fd.get('datum') ?? '').trim();
    if (!titel) return fail(400, { fehler: 'Ein Titel fehlt.' });
    if (!datum) return fail(400, { fehler: 'Datum fehlt.' });
    try {
      await bffFetch(ctx.base, '/api/goals', ctx.token, fetch, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: titel, date: datum, priority: String(fd.get('prio') ?? 'B') }),
      });
      return { zielOk: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },

  zielUmschalten: async ({ locals, fetch, request }) => {
    const ctx = bffCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '');
    if (!id) return fail(400, { fehler: 'id fehlt' });
    const status = fd.get('erreicht') === '1' ? 'planned' : 'achieved';
    try {
      await bffFetch(ctx.base, `/api/goals/${id}`, ctx.token, fetch, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status }),
      });
      return { zielOk: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },

  zielLoeschen: async ({ locals, fetch, request }) => {
    const ctx = bffCtx(locals);
    if (!ctx) return fail(401, { fehler: 'nicht angemeldet' });
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '');
    if (!id) return fail(400, { fehler: 'id fehlt' });
    try {
      await bffFetch(ctx.base, `/api/goals/${id}`, ctx.token, fetch, { method: 'DELETE' });
      return { zielOk: true };
    } catch (err) {
      return fail(502, { fehler: String(err) });
    }
  },
};
