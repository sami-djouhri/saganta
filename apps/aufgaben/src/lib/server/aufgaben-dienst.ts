import { AUFGABEN_API_BASE_URL, PROJECTDECK_API_BASE_URL } from '$app/env/private';
import { issueBackendToken, type SagantaUser } from '@saganta/auth';
import { backendSecret, type Aufgabe, type Planung, type Unteraufgabe, type Zeitfenster } from '#lib/aufgaben-bff.ts';

export const AUFGABEN_API_AUDIENCE = 'aufgaben-api';

/** So liefert der Dienst eine Aufgabe. */
export interface DienstAufgabe {
  id: string;
  titel: string;
  notiz: string | null;
  prioritaet: 'hoch' | 'mittel' | 'niedrig';
  faellig: string | null;
  tag: string | null;
  termin_id: string | null;
  start: string | null;
  ende: string | null;
  dauer_min: number | null;
  energie: 'niedrig' | 'mittel' | 'hoch' | null;
  energie_vorbelegt?: 'niedrig' | 'mittel' | 'hoch' | null;
  erledigt: boolean;
  erledigt_am: string | null;
  verschoben: number;
  erstellt_am?: string | null;
  tageszeit?: string | null;
  zeitfenster?: Zeitfenster[] | null;
  unteraufgaben?: Unteraufgabe[] | null;
  projekt?: string | null;
  weitere_projekte?: string[] | null;
  liste_id?: string | null;
  turnus_tage?: number | null;
  wo?: 'rechner' | 'telefon' | 'unterwegs' | 'ort' | null;
  ort_name?: string | null;
  wartet_bis?: string | null;
  wartet_auf_id?: string | null;
  wartet_grund?: string | null;
}

export interface DienstPlan {
  datum: string;
  festgelegt: boolean;
  minuten: number;
  vorschlaege: { aufgabe_id: string; titel: string; start: string; ende: string; minuten: number; grund: string | null }[];
  zurueck: { aufgabe_id: string; titel: string; grund: string }[];
  ohne_fenster: string[];
}

/** ⚠️ Der Dienst sagt Energie deutsch, die Oberflaeche (vom Kalender her) englisch. */
const ENERGIE_ZU_OBERFLAECHE = { niedrig: 'low', mittel: 'medium', hoch: 'high' } as const;
const ENERGIE_ZUM_DIENST: Record<string, 'niedrig' | 'mittel' | 'hoch'> = {
  low: 'niedrig',
  medium: 'mittel',
  high: 'hoch',
};

export function energieZumDienst(wert: string | null): 'niedrig' | 'mittel' | 'hoch' | null {
  return wert ? (ENERGIE_ZUM_DIENST[wert] ?? null) : null;
}

export function alsAufgabe(d: DienstAufgabe): Aufgabe {
  return {
    id: d.id,
    title: d.titel,
    description: d.notiz,
    priority: d.prioritaet,
    due_date: d.faellig,
    completed: d.erledigt,
    completed_at: d.erledigt_am,
    status: d.erledigt ? 'done' : 'open',
    estimated_minutes: d.dauer_min,
    planned_date: d.tag,
    scheduled_start: d.start,
    scheduled_end: d.ende,
    energy_required: d.energie ? ENERGIE_ZU_OBERFLAECHE[d.energie] : null,
    energie_vorbelegt: d.energie_vorbelegt ? ENERGIE_ZU_OBERFLAECHE[d.energie_vorbelegt] : null,
    // Der Projekt-Slug ist die Kennung: `Projekt.id` ist hier der Slug.
    project_id: d.projekt ?? null,
    weitere_projekte: d.weitere_projekte ?? null,
    liste_id: d.liste_id ?? null,
    defer_count: d.verschoben,
    angelegt_am: d.erstellt_am ?? null,
    tageszeit: d.tageszeit ?? null,
    zeitfenster: d.zeitfenster ?? null,
    unteraufgaben: d.unteraufgaben ?? null,
    turnus_tage: d.turnus_tage ?? null,
    wo: d.wo ?? null,
    ort_name: d.ort_name ?? null,
    wartet_bis: d.wartet_bis ?? null,
    wartet_auf_id: d.wartet_auf_id ?? null,
    wartet_grund: d.wartet_grund ?? null,
  };
}

/** Der Plan im Format, das `Tagesplan.svelte` kennt. */
export function alsPlanung(p: DienstPlan): Planung {
  return {
    date: p.datum,
    committed: p.festgelegt,
    planned_minutes: p.minuten,
    suggestions: p.vorschlaege.map((v) => ({
      todo_id: v.aufgabe_id,
      title: v.titel,
      start: v.start,
      end: v.ende,
      minutes: v.minuten,
      reason: v.grund,
    })),
    deferred: [
      ...p.zurueck.map((z) => ({
        todo_id: z.aufgabe_id,
        title: z.titel,
        reason: z.grund === 'energie' ? 'zu anstrengend für heute' : z.grund === 'kapazitaet' ? 'der Tag ist voll genug' : z.grund,
      })),
      // Der Planer nennt diese nicht; ohne die Zeile saehe ein voller Tag aus
      // wie ein leerer Vorrat.
      // Eigene Kennung je Zeile: `Tagesplan.svelte` schluesselt nach todo_id.
      ...p.ohne_fenster.map((titel, i) => ({ todo_id: `ohne-fenster-${i}`, title: titel, reason: 'kein freies Fenster lang genug' })),
    ],
  };
}

export function aufgabenToken(user: SagantaUser): string {
  return issueBackendToken({ user, secret: backendSecret(), audience: AUFGABEN_API_AUDIENCE, ttlSeconds: 60 });
}

export const PROJECTDECK_API_AUDIENCE = 'projectdeck-api';

/** So liefert das ProjectDeck ein Projekt, soweit die Aufgaben es brauchen. */
export interface DeckProjekt {
  id: number;
  slug: string;
  name: string;
  status: string;
  eltern_ids?: number[];
  kinder_ids?: number[];
}

/**
 * Die Projekte des ProjectDecks, nur fuer Namen und Auswahl.
 *
 * Fail-soft: ohne Adresse oder bei einem Fehler eine leere Liste. Die Aufgaben
 * tragen den Slug selbst, die Seite zeigt dann einen Namen aus dem Slug.
 */
export async function ladeDeckProjekte(user: SagantaUser | null | undefined, fetcher: typeof fetch): Promise<DeckProjekt[]> {
  const basis = PROJECTDECK_API_BASE_URL;
  if (!user || !basis) return [];
  const token = issueBackendToken({ user, secret: backendSecret(), audience: PROJECTDECK_API_AUDIENCE, ttlSeconds: 60 });
  try {
    const res = await fetcher(`${basis.replace(/\/$/, '')}/api/projects`, {
      headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' },
    });
    if (!res.ok) {
      console.warn(`Projektnamen nicht abrufbar: ProjectDeck antwortet ${res.status}`);
      return [];
    }
    const roh = (await res.json()) as unknown;
    return Array.isArray(roh) ? (roh as DeckProjekt[]) : [];
  } catch (err) {
    console.warn(`Projektnamen nicht abrufbar: ${String(err)}`);
    return [];
  }
}

export async function naechsterSchrittSetzen(
  user: SagantaUser,
  fetcher: typeof fetch,
  slug: string,
  schritt: string,
): Promise<string> {
  const basis = PROJECTDECK_API_BASE_URL;
  if (!basis) throw new Error('ProjectDeck nicht eingerichtet');
  const kopf = () => ({
    Authorization: `Bearer ${issueBackendToken({ user, secret: backendSecret(), audience: PROJECTDECK_API_AUDIENCE, ttlSeconds: 60 })}`,
    Accept: 'application/json',
  });
  const wurzel = basis.replace(/\/$/, '');
  const res = await fetcher(`${wurzel}/api/projects/by-slug/${encodeURIComponent(slug)}`, { headers: kopf() });
  if (!res.ok) throw new Error(res.status === 404 ? 'Das Projekt gibt es im ProjectDeck nicht.' : `ProjectDeck antwortet ${res.status}`);
  const projekt = (await res.json()) as DeckProjekt;
  const patch = await fetcher(`${wurzel}/api/projects/${projekt.id}`, {
    method: 'PATCH',
    headers: { ...kopf(), 'Content-Type': 'application/json' },
    body: JSON.stringify({ next_action: schritt.slice(0, 500) }),
  });
  if (!patch.ok) throw new Error(`ProjectDeck antwortet ${patch.status}`);
  return projekt.name;
}

/** Zugriffs-Kontext. `null`, solange kein Nutzer oder keine Adresse. */
export function dienstCtx(locals: App.Locals): { base: string; token: string } | null {
  if (!locals.user || !AUFGABEN_API_BASE_URL) return null;
  return { base: AUFGABEN_API_BASE_URL, token: aufgabenToken(locals.user) };
}

export async function dienstFetch<T>(
  ctx: { base: string; token: string },
  pfad: string,
  fetcher: typeof fetch,
  init: { method?: string; json?: unknown } = {},
): Promise<T> {
  const res = await fetcher(`${ctx.base.replace(/\/$/, '')}${pfad}`, {
    method: init.method ?? 'GET',
    headers: {
      Authorization: `Bearer ${ctx.token}`,
      Accept: 'application/json',
      ...(init.json !== undefined ? { 'Content-Type': 'application/json' } : {}),
    },
    body: init.json !== undefined ? JSON.stringify(init.json) : undefined,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`aufgaben-api ${res.status}: ${text.slice(0, 200)}`);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
