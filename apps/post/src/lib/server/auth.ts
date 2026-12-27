import { AUTH_COOKIE_NAME, AUTH_LOGIN_URL, AUTH_LOGIN_URLS, AUTH_SERVICE_URL } from '$app/env/private';
import { loadBetterAuthConfig, type BetterAuthConfig } from '@saganta/auth';

// Auth-Authority ist der zentrale saganta-auth-Service (better-auth).
// Diese App hostet keine Login-UI: unauthentifiziert → Redirect auf shell /login
// (AUTH_LOGIN_URL=https://saganta.de/login). Lazy + memoized; die Werte liest kit 3 beim Start.
let cached: BetterAuthConfig | undefined;
export function getAuthConfig(): BetterAuthConfig {
  return (cached ??= loadBetterAuthConfig({ AUTH_SERVICE_URL, AUTH_LOGIN_URL, AUTH_LOGIN_URLS, AUTH_COOKIE_NAME }));
}
