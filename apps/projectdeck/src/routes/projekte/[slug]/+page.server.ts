import { error, fail } from '@sveltejs/kit';
import { notizDazuAusFormular, notizenZuEinem, projektbuchVon } from '@saganta/notizen-anschluss';
import { notizAnschluss } from '$lib/server/notizen';
import { api } from '$lib/projectdeck-api';
import { stundenLesen } from '$lib/verwaltung';
import type {
  Akte,
  KontaktAuswahl,
  AISuggest,
  Asset,
  Milestone,
  Project,
  Readiness,
  Aufgabe,
  Logbuch,
  ProjektZeit,
  Review,
} from '$lib/types';
import type { Actions, PageServerLoad } from './$types';

async function resolve(locals: App.Locals, fetch: typeof globalThis.fetch, slug: string) {
  return api<Project>(locals.user!, `/api/projects/by-slug/${slug}`, fetch);
}

export const load: PageServerLoad = async ({ locals, fetch, params }) => {
  if (!locals.user) throw error(401, 'no session');
  let project: Project;
  try {
    project = await resolve(locals, fetch, params.slug);
  } catch {
    throw error(404, 'Projekt nicht gefunden');
  }
  const u = locals.user;
  const base = `/api/projects/${project.id}`;
  // Aufgaben liegen im Aufgaben-Dienst; offene und erledigte sind dort zwei
  // Abfragen. Faellt der Dienst aus, bleibt die Projektansicht bedienbar und
  // sagt das, statt „Keine Aufgaben" zu behaupten.
  const aufgabenLaden = Promise.all([
    api<Aufgabe[]>(u, `${base}/aufgaben`, fetch),
    api<Aufgabe[]>(u, `${base}/aufgaben?erledigte=true`, fetch),
  ]).then(
    ([offen, erledigt]) => ({ aufgaben: [...offen, ...erledigt], aufgabenFehlen: false }),
    () => ({ aufgaben: [] as Aufgabe[], aufgabenFehlen: true }),
  );
  const [{ aufgaben, aufgabenFehlen }, assets, milestones, reviews, readiness, shutdown] = await Promise.all([
    aufgabenLaden,
    api<Asset[]>(u, `${base}/assets`, fetch),
    api<Milestone[]>(u, `${base}/milestones`, fetch),
    api<Review[]>(u, `${base}/reviews`, fetch),
    api<Readiness>(u, `${base}/readiness`, fetch),
    api<Readiness>(u, `${base}/shutdown`, fetch),
  ]);
  const [notizen, projektbuch, akte, alleProjekte, kontaktAuswahl, logbuch, zeit] = await Promise.all([
    notizenZuEinem('projekt', project.slug, notizAnschluss(locals, fetch)),
    projektbuchVon(project.slug, notizAnschluss(locals, fetch)),
    api<Akte>(u, `${base}/akte`, fetch).catch(() => null),
    api<Project[]>(u, '/api/projects', fetch).catch(() => [] as Project[]),
    api<KontaktAuswahl[]>(u, '/api/kontakte-auswahl', fetch).catch(() => null),
    api<Logbuch>(u, `${base}/logbuch`, fetch).catch(() => null),
    api<ProjektZeit>(u, `${base}/zeit`, fetch).catch(() => null),
  ]);
  return {
    akte,
    logbuch,
    zeit,
    alleProjekte,
    kontaktAuswahl,
    project,
    aufgaben,
    aufgabenFehlen,
    assets,
    milestones,
    reviews,
    readiness,
    shutdown,
    notizen,
    projektbuch,
  };
};

function num(v: FormDataEntryValue | null): number | undefined {
  const n = Number(v);
  return v === null || v === '' || Number.isNaN(n) ? undefined : n;
}

export const actions: Actions = {
  /**
   * Notiz zum Projekt: neu anlegen oder eine vorhandene anhaengen.
   *
   * Der Knopf sitzt am Projekt und nicht in den Notizen, weil genau das der
   * Grund war, warum die Verknuepfungen seit ihrem Bau null Mal benutzt wurden.
   * `ref` ist der **Slug**, siehe `lib/server/notizen.ts`.
   */
  notizDazu: async ({ request, locals, fetch }) => {
    if (!locals.user) return fail(401, { error: 'nicht angemeldet' });
    const erg = await notizDazuAusFormular(await request.formData(), notizAnschluss(locals, fetch));
    if (!erg.ok) return fail(400, { notizFehler: erg.fehler });
    return { notiz: erg.notiz };
  },

  updateProject: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    const body: Record<string, unknown> = {};
    for (const [k, v] of f.entries()) {
      if (v === '') continue;
      if (k === '_has_auto_schedule' || k === 'can_auto_schedule') continue; // s.u. separat
      if (['priority', 'weekly_time_budget_minutes', 'review_interval_days'].includes(k))
        body[k] = Number(v);
      else body[k] = v;
    }
    // can_auto_schedule ist eine Checkbox, "nicht gesendet" ist mehrdeutig (unchecked
    // ODER Feld gar nicht im Formular: eingeklapptes "Erweitert" bzw. eines der anderen
    // updateProject-Teilformulare). Nur setzen, wenn der Marker beweist, dass die Checkbox
    // im Formular war, sonst schalteten Teil-Speicherungen can_auto_schedule still auf false.
    if (f.has('_has_auto_schedule')) {
      body.can_auto_schedule = f.get('can_auto_schedule') === 'on';
    }
    try {
      await api(locals.user!, `/api/projects/${p.id}`, fetch, {
        method: 'PATCH',
        body: JSON.stringify(body),
      });
    } catch (err) {
      return fail(502, { error: String(err) });
    }
    return { ok: true };
  },

  /**
   * Wochenbudget setzen oder entfernen. Eigene Aktion, weil `updateProject`
   * leere Felder auslaesst: dort liesse sich ein Budget nie wieder entfernen.
   */
  budgetSetzen: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const minuten = stundenLesen(String((await request.formData()).get('stunden') ?? ''));
    if (minuten === null) return fail(400, { error: 'Das Wochenbudget ist nicht lesbar, z. B. 3, 1,5 oder 1:30.' });
    try {
      await api(locals.user!, `/api/projects/${p.id}`, fetch, {
        method: 'PATCH',
        body: JSON.stringify({ weekly_time_budget_minutes: minuten }),
      });
    } catch (err) {
      return fail(502, { error: String(err) });
    }
    return { ok: true };
  },

  logbuchEintragen: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const text = String((await request.formData()).get('text') ?? '').trim();
    if (!text) return fail(400, { error: 'Der Eintrag ist leer.' });
    try {
      await api(locals.user!, `/api/projects/${p.id}/logbuch`, fetch, {
        method: 'POST',
        body: JSON.stringify({ text: text.slice(0, 4000) }),
      });
    } catch (err) {
      return fail(502, { error: String(err) });
    }
    return { ok: true };
  },

  /** Nur eigene Eintraege (`l<zahl>`); Vermerke lehnt der Dienst mit 409 ab. */
  logbuchLoeschen: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const id = /^l(\d+)$/.exec(String((await request.formData()).get('id') ?? ''))?.[1];
    if (!id) return fail(400, { error: 'Nur eigene Einträge lassen sich löschen.' });
    try {
      await api(locals.user!, `/api/projects/${p.id}/logbuch/${id}`, fetch, { method: 'DELETE' });
    } catch (err) {
      return fail(502, { error: String(err) });
    }
    return { ok: true };
  },

  /** Oberprojekte ersetzen (Mehrfachauswahl). Leer = steht oben. */
  setEltern: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    const eltern_ids = f.getAll('eltern_id').map(Number).filter((n) => Number.isInteger(n) && n > 0);
    try {
      await api(locals.user!, `/api/projects/${p.id}/eltern`, fetch, {
        method: 'PUT',
        body: JSON.stringify({ eltern_ids }),
      });
    } catch (err) {
      return fail(422, { error: String(err).includes('Kreis') ? 'Das wäre ein Kreis: das gewählte Oberprojekt hängt schon unter diesem Projekt.' : String(err) });
    }
    return { ok: true };
  },

  kontaktAnheften: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    const kontakt_id = String(f.get('kontakt_id') ?? '').trim();
    if (!kontakt_id) return fail(400, { error: 'Bitte einen Kontakt wählen.' });
    try {
      await api(locals.user!, `/api/projects/${p.id}/kontakte`, fetch, {
        method: 'POST',
        body: JSON.stringify({ kontakt_id, rolle: String(f.get('rolle') ?? '').trim() || null }),
      });
    } catch (err) {
      return fail(String(err).includes('409') ? 409 : 502, {
        error: String(err).includes('409') ? 'Der Kontakt steht schon am Projekt.' : String(err),
      });
    }
    return { ok: true };
  },

  kontaktRolle: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    try {
      await api(locals.user!, `/api/projects/${p.id}/kontakte/${f.get('verweis_id')}`, fetch, {
        method: 'PATCH',
        body: JSON.stringify({ rolle: String(f.get('rolle') ?? '').trim() || null }),
      });
    } catch (err) {
      return fail(502, { error: String(err) });
    }
    return { ok: true };
  },

  kontaktLoesen: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    try {
      await api(locals.user!, `/api/projects/${p.id}/kontakte/${f.get('verweis_id')}`, fetch, {
        method: 'DELETE',
      });
    } catch (err) {
      return fail(502, { error: String(err) });
    }
    return { ok: true };
  },

  addTask: async ({ request, locals, fetch, params }) => {
    const eigenes = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    // In einem Oberprojekt darf die neue Aufgabe gleich in ein Unterprojekt.
    const ziel = Number(f.get('projekt_id') ?? '');
    const p = Number.isInteger(ziel) && ziel > 0 ? { id: ziel } : eigenes;
    const titel = String(f.get('titel') ?? '').trim();
    if (!titel) return fail(400, { error: 'Titel fehlt' });
    const prioritaet = String(f.get('prioritaet') ?? 'mittel');
    try {
      await api(locals.user!, `/api/projects/${p.id}/aufgaben`, fetch, {
        method: 'POST',
        body: JSON.stringify({
          titel,
          dauer_min: num(f.get('dauer_min')),
          prioritaet: ['hoch', 'mittel', 'niedrig'].includes(prioritaet) ? prioritaet : 'mittel',
          faellig: f.get('faellig') || null,
        }),
      });
    } catch (err) {
      return fail(502, { error: String(err) });
    }
    return { ok: true };
  },

  taskStatus: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    const ziel = f.get('erledigt') === 'ja' ? 'erledigt' : 'offen';
    try {
      await api(locals.user!, `/api/projects/${p.id}/aufgaben/${f.get('id')}/${ziel}`, fetch, {
        method: 'POST',
      });
    } catch (err) {
      return fail(502, { error: String(err) });
    }
    return { ok: true };
  },

  deleteTask: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    try {
      await api(locals.user!, `/api/projects/${p.id}/aufgaben/${f.get('id')}`, fetch, {
        method: 'DELETE',
      });
    } catch (err) {
      return fail(502, { error: String(err) });
    }
    return { ok: true };
  },

  addAsset: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    await api(locals.user!, `/api/projects/${p.id}/assets`, fetch, {
      method: 'POST',
      body: JSON.stringify({
        type: f.get('type') || 'link',
        label: String(f.get('label') ?? '').trim() || 'Asset',
        value: String(f.get('value') ?? '').trim(),
        url: f.get('url') || null,
      }),
    });
    return { ok: true };
  },

  deleteAsset: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    await api(locals.user!, `/api/projects/${p.id}/assets/${f.get('id')}`, fetch, {
      method: 'DELETE',
    });
    return { ok: true };
  },

  addMilestone: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    await api(locals.user!, `/api/projects/${p.id}/milestones`, fetch, {
      method: 'POST',
      body: JSON.stringify({
        title: String(f.get('title') ?? '').trim() || 'Milestone',
        target_date: f.get('target_date') || null,
      }),
    });
    return { ok: true };
  },

  toggleMilestone: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    // Der Knopf schickt den GEWUENSCHTEN Zustand mit, nicht den aktuellen:
    // sonst entscheidet die Reihenfolge zweier Klicks, was am Ende steht.
    const ziel = String(f.get('status') ?? 'erreicht');
    await api(locals.user!, `/api/projects/${p.id}/milestones/${f.get('id')}`, fetch, {
      method: 'PATCH',
      body: JSON.stringify({ status: ziel }),
    });
    return { ok: true };
  },

  deleteMilestone: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    await api(locals.user!, `/api/projects/${p.id}/milestones/${f.get('id')}`, fetch, {
      method: 'DELETE',
    });
    return { ok: true };
  },

  addReview: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    await api(locals.user!, `/api/projects/${p.id}/reviews`, fetch, {
      method: 'POST',
      body: JSON.stringify({
        decision: String(f.get('decision') ?? 'keep_active'),
        notes: f.get('notes') || null,
        next_action: f.get('next_action') || null,
        new_status: f.get('new_status') || null,
        new_priority: num(f.get('new_priority')) ?? null,
      }),
    });
    return { ok: true };
  },

  saveReadiness: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    const items: Record<string, { done: boolean; note: string | null }> = {};
    for (const key of f.getAll('item_key') as string[]) {
      items[key] = { done: f.get(`done_${key}`) === 'on', note: null };
    }
    await api(locals.user!, `/api/projects/${p.id}/readiness`, fetch, {
      method: 'PUT',
      body: JSON.stringify({ items }),
    });
    return { ok: true };
  },

  saveShutdown: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    const items: Record<string, { done: boolean; note: string | null }> = {};
    for (const key of f.getAll('item_key') as string[]) {
      items[key] = { done: f.get(`done_${key}`) === 'on', note: null };
    }
    await api(locals.user!, `/api/projects/${p.id}/shutdown`, fetch, {
      method: 'PUT',
      body: JSON.stringify({ items }),
    });
    return { ok: true };
  },

  ai: async ({ request, locals, fetch, params }) => {
    const p = await resolve(locals, fetch, params.slug);
    const f = await request.formData();
    const kind = String(f.get('kind') ?? 'review');
    const path =
      kind === 'shutdown'
        ? 'ai/shutdown'
        : kind === 'deadline'
          ? 'ai/deadline-plan'
          : 'ai/review';
    try {
      const res = await api<AISuggest>(locals.user!, `/api/projects/${p.id}/${path}`, fetch);
      return { ok: true, ai: res };
    } catch (err) {
      return fail(502, { error: String(err) });
    }
  },
};
