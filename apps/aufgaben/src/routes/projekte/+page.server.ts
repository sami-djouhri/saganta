import type { PageServerLoad } from './$types';
import { aufgabenAktionen } from '#lib/server/aktionen.ts';
import { ladeBestand } from '#lib/server/laden.ts';

export const load: PageServerLoad = async ({ locals, fetch }) => {
  return ladeBestand(locals, fetch, { mitErledigten: false });
};

export const actions = aufgabenAktionen;
