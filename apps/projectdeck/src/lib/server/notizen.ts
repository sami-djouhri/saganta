import { env } from '$env/dynamic/private';
import { anschlussAus, type Anschluss } from '@saganta/notizen-anschluss';

export { type NotizKurz } from '@saganta/notizen-anschluss';

export function notizAnschluss(locals: App.Locals, fetcher: typeof fetch): Anschluss | null {
  return anschlussAus(env, locals.user, fetcher);
}
