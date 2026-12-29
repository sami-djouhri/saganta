import { createBetterAuthHandle } from '@saganta/auth';
import type { Handle } from '@sveltejs/kit/hooks';
import { getAuthConfig } from '#lib/server/auth.ts';

// Jede Seite dieser App zeigt eigene Kontakte; /orte.json und /kontaktwahl.json sind nur fuer den
// Hook oeffentlich und pruefen die Anmeldung selbst.
export const handle: Handle = createBetterAuthHandle({
  cfg: getAuthConfig,
  publicPaths: ['/healthz', '/robots.txt', '/favicon.ico', '/login', '/orte.json', '/kontaktwahl.json'],
});
