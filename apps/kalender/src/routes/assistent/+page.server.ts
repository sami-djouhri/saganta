import { redirect } from '@sveltejs/kit';
import { ctx } from '#lib/server/gewohnheiten.ts';
import type { PageServerLoad } from './$types';

/** Kalender-Assistent (Chat). Der Verlauf lebt nur im Browser, hier wird nichts gespeichert. */
export const load: PageServerLoad = async ({ locals }) => {
  if (!ctx(locals)) redirect(303, '/');
  return {};
};
