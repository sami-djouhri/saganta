import { defineEnvVars } from '@sveltejs/kit/env';

// SvelteKit 3 (Aufgabe 0d4f5e9e): jede Umgebungsvariable wird hier angemeldet und
// kommt aus $app/env/private. Alle sind optional wie bisher unter $env/dynamic/private;
// wer eine braucht, prueft sie beim Aufruf selbst (backendBaseUrl, loadBetterAuthConfig).
// Gelesen wird beim Start, nicht je Anfrage; im Container ist das dasselbe.
// Ein Bild dient vier Diensten (fitness, mealprep, lager, einkaufsliste), jeder mit
// eigener env_file.
const optional = (wert: string | undefined) => wert;

export const variables = defineEnvVars({
  // @saganta/auth (loadBetterAuthConfig)
  AUTH_SERVICE_URL: { schema: optional },
  AUTH_LOGIN_URL: { schema: optional },
  AUTH_LOGIN_URLS: { schema: optional },
  AUTH_COOKIE_NAME: { schema: optional },
  // Proxy auf das native Backend
  BACKEND_URL: { schema: optional },
  ALLOWED_SUBS: { schema: optional },
  TENANT_SECRET: { schema: optional },
  // Kennung in /healthz
  APP_NAME: { schema: optional },
});
