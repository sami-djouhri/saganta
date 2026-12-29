import type { PageServerLoad } from './$types';
import { aufgabenAktionen, type PapierkorbEintrag } from '#lib/server/aktionen.ts';
import { dienstCtx, dienstFetch } from '#lib/server/aufgaben-dienst.ts';

export const load: PageServerLoad = async ({ locals, fetch }) => {
  const ctx = dienstCtx(locals);
  if (!ctx) return { eintraege: [] as PapierkorbEintrag[], fehler: null };
  try {
    return { eintraege: await dienstFetch<PapierkorbEintrag[]>(ctx, '/api/papierkorb', fetch), fehler: null };
  } catch (err) {
    return { eintraege: [] as PapierkorbEintrag[], fehler: String(err) };
  }
};

export const actions = aufgabenAktionen;
