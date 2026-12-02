import { betterAuth } from 'better-auth';
import { bearer } from 'better-auth/plugins';
import { Pool } from 'pg';
import { sendResetMail, sendVerificationMail } from './email.js';
import { vertrauteZiele } from './raeume.js';

function required(key: string): string {
  const value = process.env[key];
  if (!value) {
    throw new Error(`[saganta-auth] Pflicht-Env fehlt: ${key}`);
  }
  return value;
}

const baseURL = process.env.BETTER_AUTH_URL ?? 'http://localhost:3000';

const cookieDomain = process.env.AUTH_COOKIE_DOMAIN ?? '';

// Allowlist fuer Origins UND Weiterleitungsziele -- die Begruendung, warum die
// Anmelde-Raeume dazugehoeren, steht bei `vertrauteZiele` in raeume.ts.
const trustedOrigins = vertrauteZiele(
  process.env.AUTH_TRUSTED_ORIGINS,
  process.env.AUTH_LOGIN_URLS,
  cookieDomain,
);

// Nur für lokale http-Entwicklung auf 'true' setzen, sonst immer Secure-Cookies.
const useSecureCookies = process.env.AUTH_INSECURE_COOKIES !== 'true';

// pg-Falle: ohne 'error'-Listener crasht ein idle-client-Fehler (z. B. DB-Neustart,
// Verbindungsabbruch) den gesamten Prozess. Abfangen + loggen, Pool heilt selbst.
// Exportiert, weil server.ts den Tarif am Konto setzt (POST /api/intern/tarif).
// Denselben Pool nutzen statt einen zweiten aufzumachen: eine Verbindungsquelle,
// ein Fehler-Listener, ein Ort zum Nachsehen.
export const pool = new Pool({ connectionString: required('DATABASE_URL') });
pool.on('error', (err) => {
  console.error('[saganta-auth] Postgres-Pool-Fehler (idle client):', err.message);
});

export const auth = betterAuth({
  baseURL,
  secret: required('BETTER_AUTH_SECRET'),
  database: pool,
  emailAndPassword: {
    enabled: true,
    disableSignUp: process.env.AUTH_ALLOW_SIGNUP !== 'true',
    requireEmailVerification: true,
    sendResetPassword: async ({ user, url, token }) => {
      await sendResetMail(user.email, user.name ?? undefined, token, url);
    },
    resetPasswordTokenExpiresIn: 60 * 60, // 1h
  },
  emailVerification: {
    // Bestätigungs-Mail automatisch beim Signup versenden.
    sendOnSignUp: true,
    // Nach erfolgreicher Verifizierung direkt eingeloggt weiterleiten.
    autoSignInAfterVerification: true,
    expiresIn: 60 * 60, // 1h
    sendVerificationEmail: async ({ user, token }) => {
      await sendVerificationMail(user.email, user.name ?? undefined, token);
    },
  },
  user: {
    additionalFields: {
      plan: { type: 'string', defaultValue: 'free', required: false, input: false },
      // Zustand des Abos aus Stripe-Sicht (active/past_due/canceled). Rein
      // informativ fuer die Oberflaeche; ueber Merkmale entscheidet `plan`.
      planStatus: { type: 'string', required: false, input: false },
    },
  },
  session: {
    expiresIn: 60 * 60 * 24 * 90, // 90 Tage
    updateAge: 60 * 60 * 24, // täglich gleitend verlängern
  },
  advanced: {
    cookiePrefix: 'saganta',
    crossSubDomainCookies: {
      // Nur einschalten, wenn es auch eine Domaene gibt. Mit leerem `domain`
      // stellt better-auth ein Cookie fuer "" aus, das kein Browser annimmt:
      // die Anmeldung schiene dann zu gelingen und waere beim naechsten
      // Aufruf weg. Aus heisst schlicht host-only, und das funktioniert.
      enabled: Boolean(cookieDomain),
      domain: cookieDomain,
    },
    useSecureCookies,
    // SG-02: Ohne aufgelöste Client-IP fällt better-auths Rate-Limiter auf EINEN
    // globalen per-Path-Bucket ("no-trusted-ip") zurück → ein Client kann Login/
    // Signup/Reset für ALLE sperren (DoS/Lockout). auth.saganta.de läuft hinter
    // Cloudflare; CF setzt die echte Client-IP single-value in `cf-connecting-ip`
    // (kein mehrgliedriges x-forwarded-for-Problem, kein trustedProxies-Count nötig).
    // Header per Env übersteuerbar, falls die Proxy-Kette einen anderen durchreicht.
    ipAddress: {
      ipAddressHeaders: (process.env.AUTH_IP_HEADERS ?? 'cf-connecting-ip')
        .split(',')
        .map((h) => h.trim())
        .filter(Boolean),
    },
  },
  trustedOrigins,
  plugins: [bearer()],
});

export type Auth = typeof auth;
