import { weiter } from '#lib/server/durchreichen.ts';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = ({ locals, fetch }) => weiter(locals, fetch, '/api/tresor');

export const PUT: RequestHandler = async ({ locals, fetch, request }) =>
  weiter(locals, fetch, '/api/tresor', { method: 'PUT', json: await request.json() }, 201);
