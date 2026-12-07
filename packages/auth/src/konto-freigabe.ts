import { createHmac, timingSafeEqual } from 'node:crypto';
import type { Cookies } from '@sveltejs/kit';
import type { BetterAuthConfig } from './better-auth.js';

export const FREIGABE_COOKIE = 'saganta_konto_frei';

/**
 * Wie lange eine Freigabe traegt.
 *
 * Zehn Minuten sind lang genug, um ein Passwort zu aendern und danach noch die
 * Abo-Seite anzusehen, und kurz genug, dass ein offen stehender Laptop nicht
 * den Rest des Tages ein offenes Konto bedeutet.
 */
export const FREIGABE_DAUER_S = 600;

export async function pruefePasswort(
  cfg: BetterAuthConfig,
  email: string,
  passwort: string,
): Promise<{ ok: boolean; fehler?: string }> {
  let antwort: Response;
  try {
    antwort = await fetch(`${cfg.authServiceUrl}/api/auth/sign-in/email`, {
      method: 'POST',
      headers: {
        'content-type': 'application/json',
        accept: 'application/json',
        origin: new URL(cfg.authServiceUrl).origin,
      },
      body: JSON.stringify({ email, password: passwort }),
    });
  } catch {
    // Fail-closed: ist der Auth-Dienst nicht erreichbar, gibt es keine
    // Freigabe. Die Alternative waere, im Stoerungsfall durchzuwinken.
    return { ok: false, fehler: 'Anmeldedienst nicht erreichbar.' };
  }

  if (!antwort.ok) {
    return { ok: false, fehler: 'Passwort stimmt nicht.' };
  }

  const kekse = antwort.headers.getSetCookie?.() ?? [];
  const kopf = kekse.map((k) => k.split(';')[0]).join('; ');
  if (kopf) {
    try {
      await fetch(`${cfg.authServiceUrl}/api/auth/sign-out`, {
        method: 'POST',
        headers: {
          cookie: kopf,
          'content-type': 'application/json',
          origin: new URL(cfg.authServiceUrl).origin,
        },
      });
    } catch {
      // bewusst still: siehe oben
    }
  }

  return { ok: true };
}

function unterschrift(sub: string, gueltigBis: number, geheimnis: string): string {
  return createHmac('sha256', geheimnis).update(`${sub}.${gueltigBis}`).digest('base64url');
}

/** Stellt den Freigabe-Zettel aus und legt ihn als Cookie ab. */
export function setzeFreigabe(
  cookies: Cookies,
  sub: string,
  geheimnis: string,
  sicher: boolean,
): void {
  const gueltigBis = Math.floor(Date.now() / 1000) + FREIGABE_DAUER_S;
  const wert = `${gueltigBis}.${unterschrift(sub, gueltigBis, geheimnis)}`;
  cookies.set(FREIGABE_COOKIE, wert, {
    path: '/',
    httpOnly: true,
    sameSite: 'lax',
    secure: sicher,
    maxAge: FREIGABE_DAUER_S,
  });
}

/** Ist eine gueltige Freigabe fuer diesen `sub` vorhanden? */
export function hatFreigabe(cookies: Cookies, sub: string, geheimnis: string): boolean {
  const roh = cookies.get(FREIGABE_COOKIE);
  if (!roh) return false;
  const trenner = roh.indexOf('.');
  if (trenner < 1) return false;

  const gueltigBis = Number(roh.slice(0, trenner));
  const mitgeschickt = roh.slice(trenner + 1);
  if (!Number.isFinite(gueltigBis) || gueltigBis < Math.floor(Date.now() / 1000)) return false;

  const erwartet = unterschrift(sub, gueltigBis, geheimnis);
  // Laengengleich vergleichen: `timingSafeEqual` wirft bei ungleicher Laenge,
  // statt abzulehnen.
  if (mitgeschickt.length !== erwartet.length) return false;
  return timingSafeEqual(Buffer.from(mitgeschickt), Buffer.from(erwartet));
}

/** Nimmt die Freigabe zurueck (nach Passwortwechsel oder auf Wunsch). */
export function loescheFreigabe(cookies: Cookies): void {
  cookies.delete(FREIGABE_COOKIE, { path: '/' });
}

export function kontoadresseFuer(
  anfrageHost: string | undefined,
  basis: string,
  raeume: Record<string, string> = {},
): string {
  const pfad = '/konto';
  if (!anfrageHost) return `${basis}${pfad}`;
  const host = (anfrageHost.split(':')[0] ?? anfrageHost).trim().toLowerCase();
  for (const [domain, adresse] of Object.entries(raeume)) {
    if (host === domain || host.endsWith('.' + domain)) {
      return `${adresse.replace(/\/$/, '')}${pfad}`;
    }
  }
  return `${basis.replace(/\/$/, '')}${pfad}`;
}
