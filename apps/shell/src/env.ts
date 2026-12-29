import { defineEnvVars } from '@sveltejs/kit/env';

// SvelteKit 3 (Aufgabe 0d4f5e9e): jede Umgebungsvariable wird hier angemeldet und
// kommt aus $app/env/private. Alle sind optional wie bisher unter $env/dynamic/private;
// wer eine braucht, prueft sie beim Aufruf selbst (loadBetterAuthConfig, shell-api).
// Gelesen wird beim Start, nicht je Anfrage; im Container ist das dasselbe.
// Das Captcha liest CAPTCHA_HMAC_KEY und CAPTCHA_MAX_NUMBER weiter ueber process.env.
const optional = (wert: string | undefined) => wert;

export const variables = defineEnvVars({
  // @saganta/auth (loadBetterAuthConfig)
  AUTH_SERVICE_URL: { schema: optional },
  AUTH_LOGIN_URL: { schema: optional },
  AUTH_LOGIN_URLS: { schema: optional },
  AUTH_COOKIE_NAME: { schema: optional },
  // Registrierung auf /login
  AUTH_ALLOW_SIGNUP: { schema: optional },
  // shell-api (Einstellungen, Loeschantrag) mit Backend-Token
  SHELL_API_BASE_URL: { schema: optional },
  SAGANTA_BACKEND_SECRET: { schema: optional },
  KALENDER_BFF_BASE_URL: { schema: optional },
  NOTIZEN_API_BASE_URL: { schema: optional },
  BRIEFKASTEN_BASE_URL: { schema: optional },
  BRIEFKASTEN_INTERNAL_TOKEN: { schema: optional },
  LIFEOPS_BASE_URL: { schema: optional },
  OWNER_SUB: { schema: optional },
  // /apps und /downloads
  DOWNLOADS_DIR: { schema: optional },
});
