import { defineEnvVars } from '@sveltejs/kit/env';

// SvelteKit 3 (Aufgabe 0d4f5e9e): jede Umgebungsvariable wird hier angemeldet und
// kommt aus $app/env/private. Alle sind optional wie bisher unter $env/dynamic/private;
// wer eine braucht, prueft sie beim Aufruf selbst (backendSecret, loadBetterAuthConfig).
// Gelesen wird beim Start, nicht je Anfrage; im Container ist das dasselbe.
const optional = (wert: string | undefined) => wert;

export const variables = defineEnvVars({
  // @saganta/auth (loadBetterAuthConfig)
  AUTH_SERVICE_URL: { schema: optional },
  AUTH_LOGIN_URL: { schema: optional },
  AUTH_LOGIN_URLS: { schema: optional },
  AUTH_COOKIE_NAME: { schema: optional },
  MAIL_API_BASE_URL: { schema: optional },
  SAGANTA_BACKEND_SECRET: { schema: optional },
  // briefkasten
  BRIEFKASTEN_BASE_URL: { schema: optional },
  BRIEFKASTEN_INTERNAL_TOKEN: { schema: optional },
  ALLOWED_SUBS: { schema: optional },
});
