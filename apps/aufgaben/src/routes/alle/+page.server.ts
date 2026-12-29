import type { PageServerLoad } from './$types';
import { aufgabenAktionen } from '#lib/server/aktionen.ts';
import { ladeBestand } from '#lib/server/laden.ts';

export const load: PageServerLoad = async ({ locals, fetch, url }) => {
  const bestand = await ladeBestand(locals, fetch, { mitErledigten: false });
  const wunsch = url.searchParams.get('projekt') ?? '';
  const startProjekt = bestand.projekte.some((p) => (p.slug ?? p.id) === wunsch) ? wunsch : '';
  return { ...bestand, startProjekt };
};

export const actions = aufgabenAktionen;
