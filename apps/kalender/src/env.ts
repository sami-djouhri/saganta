import { defineEnvVars } from '@sveltejs/kit/env';

// SvelteKit 3 (Aufgabe 0d4f5e9e): jede Umgebungsvariable wird hier angemeldet und
// kommt aus $app/env/private. Alle sind optional wie bisher unter $env/dynamic/private;
// wer eine braucht, prueft sie beim Aufruf selbst.
// Gelesen wird beim Start, nicht je Anfrage; im Container ist das dasselbe.
const optional = (wert: string | undefined) => wert;

export const variables = defineEnvVars({
  AUTH_SERVICE_URL: { schema: optional },
  AUTH_LOGIN_URL: { schema: optional },
  AUTH_LOGIN_URLS: { schema: optional },
  AUTH_COOKIE_NAME: { schema: optional },
  SAGANTA_BACKEND_SECRET: { schema: optional },
  KALENDER_BFF_BASE_URL: { schema: optional },
  KONTAKTE_API_BASE_URL: { schema: optional },
  PROJECTDECK_API_BASE_URL: { schema: optional },
  NOTIZEN_API_BASE_URL: { schema: optional },
});
