import { fail, redirect } from '@sveltejs/kit';
import { AUTH_ALLOW_SIGNUP } from '$app/env/private';
import {
  applySetCookies,
  resendVerificationEmail,
  sicheresZiel,
  signInEmail,
  signUpEmail,
} from '@saganta/auth';
import { getAuthConfig } from '#lib/server/auth.ts';
import { captchaOk, captchaEnabled } from '#lib/server/captcha.ts';
import { erfolg, fehlversuch, noetigeStufe } from '#lib/server/login-fehlversuche.ts';
import type { Actions, PageServerLoad } from './$types';

// App-interne Pfade und absolute Ziele im eigenen Domain-Raum zulassen
// (offene-Redirect-Schutz). Der zweite Fall ist noetig, seit die Suite unter
// zwei Namen laeuft: wer aus tagebuch.home.arpa zur Anmeldung geschickt
// wird, soll danach dorthin zurueck und nicht in der Shell stranden.
// Die Pruefung liegt in @saganta/auth, damit es eine Wahrheit dafuer gibt.
function safeNext(raw: string | null, eigenerHost?: string): string {
  return sicheresZiel(raw, eigenerHost);
}

function verifyCallback(origin: string): string {
  return `${origin}/login?verified=1`;
}

// Selbstregistrierung folgt demselben Schalter wie der Auth-Dienst
// (apps/auth-service/src/auth.ts, disableSignUp). Ist er zu, zeigt die Seite
// keinen Registrieren-Weg und die Aktion lehnt ab, statt ein Formular
// anzubieten, das der Dienst dann verwirft. Wieder aufmachen: AUTH_ALLOW_SIGNUP=true
// an saganta-auth UND saganta-shell.
function signupOffen(): boolean {
  return AUTH_ALLOW_SIGNUP === 'true';
}

// better-auth antwortet englisch; die Seite spricht deutsch. Unbekanntes geht
// mit einem allgemeinen Satz raus statt im Original.
function anmeldefehler(code: string | undefined, text: string | undefined): string {
  if (code === 'INVALID_EMAIL_OR_PASSWORD' || /invalid email or password/i.test(text ?? '')) {
    return 'E-Mail oder Passwort stimmen nicht.';
  }
  if (/too many requests/i.test(text ?? '')) {
    return 'Zu viele Versuche in kurzer Zeit. Bitte warte einen Moment.';
  }
  return 'Anmeldung fehlgeschlagen. Bitte versuche es noch einmal.';
}

export const load: PageServerLoad = async ({ locals, url }) => {
  // Bereits eingeloggt → direkt weiter.
  if (locals.user) {
    redirect(303, safeNext(url.searchParams.get('next'), url.host));
  }
  return {
    next: safeNext(url.searchParams.get('next'), url.host),
    captchaEnabled: captchaEnabled(),
    // Nach erfolgreichem Passwort-Reset (/reset → /login?reset=1).
    resetDone: url.searchParams.get('reset') === '1',
    // Nach Klick auf den Bestätigungslink (verifyCallback).
    verified: url.searchParams.get('verified') === '1',
    // `/login?mode=register` → direkt im Register-Tab starten.
    initialMode: signupOffen() && url.searchParams.get('mode') === 'register' ? 'register' : 'login',
    signupOffen: signupOffen(),
  };
};

export const actions: Actions = {
  login: async ({ request, cookies, url, getClientAddress }) => {
    const form = await request.formData();
    const email = String(form.get('email') ?? '').trim();
    // Tardis setzt X-Real-IP auf jedem Weg hierher und überschreibt dabei, was
    // ein Client mitschickt; getClientAddress() wäre ohne ADDRESS_HEADER nur die
    // Adresse des Tardis-Containers.
    const clientIp = request.headers.get('x-real-ip') ?? getClientAddress();
    const konto = email.toLowerCase();
    const captchaStufe = noetigeStufe(konto, clientIp);
    const password = String(form.get('password') ?? '');
    const next = safeNext((form.get('next') as string) ?? url.searchParams.get('next'), url.host);

    if (!email || !password) {
      return fail(400, { mode: 'login', email, captchaStufe, error: 'E-Mail und Passwort erforderlich.' });
    }
    if (!captchaOk(form.get('altcha') as string, captchaStufe)) {
      return fail(400, {
        mode: 'login',
        email,
        captchaStufe,
        error:
          captchaStufe > 0
            ? 'Nach mehreren Fehlversuchen dauert die Sicherheitsprüfung etwas länger. Bitte noch einmal anmelden.'
            : 'Sicherheitsprüfung fehlgeschlagen. Bitte erneut versuchen.',
      });
    }

    const result = await signInEmail(getAuthConfig(), email, password, clientIp);
    if (!result.ok) {
      // Unverifizierte Mail: Verifizierung erneut anstoßen + gezielten Hinweis zeigen.
      if (result.code === 'EMAIL_NOT_VERIFIED') {
        await resendVerificationEmail(getAuthConfig(), email, verifyCallback(url.origin));
        return fail(403, {
          mode: 'login',
          email,
          unverified: true,
          error:
            'Diese E-Mail ist noch nicht bestätigt. Wir haben dir den Bestätigungslink erneut geschickt.',
        });
      }
      fehlversuch(konto, clientIp);
      return fail(401, {
        mode: 'login',
        email,
        captchaStufe: noetigeStufe(konto, clientIp),
        error: anmeldefehler(result.code, result.error),
      });
    }
    erfolg(konto);

    applySetCookies(cookies, result.setCookies, url.host);
    redirect(303, next);
  },

  register: async ({ request, cookies, url }) => {
    const form = await request.formData();
    const email = String(form.get('email') ?? '').trim();
    const password = String(form.get('password') ?? '');
    const name = String(form.get('name') ?? '').trim();
    if (!signupOffen()) {
      return fail(403, { mode: 'login', email, name, error: 'Neue Konten legt der Betreiber an.' });
    }
    const next = safeNext((form.get('next') as string) ?? url.searchParams.get('next'), url.host);

    if (!email || !password || !name) {
      return fail(400, {
        mode: 'register',
        email,
        name,
        error: 'Name, E-Mail und Passwort erforderlich.',
      });
    }
    if (!captchaOk(form.get('altcha') as string)) {
      return fail(400, {
        mode: 'register',
        email,
        name,
        error: 'Sicherheitsprüfung fehlgeschlagen. Bitte erneut versuchen.',
      });
    }
    if (password.length < 8) {
      return fail(400, {
        mode: 'register',
        email,
        name,
        error: 'Passwort muss mindestens 8 Zeichen haben.',
      });
    }

    const result = await signUpEmail(getAuthConfig(), email, password, name);
    if (!result.ok) {
      return fail(400, {
        mode: 'register',
        email,
        name,
        error: result.error ?? 'Registrierung fehlgeschlagen.',
      });
    }

    applySetCookies(cookies, result.setCookies, url.host);
    return { registered: true, email, next };
  },

  resend: async ({ request, url }) => {
    const form = await request.formData();
    const email = String(form.get('email') ?? '').trim();
    if (!email) {
      return fail(400, { mode: 'login', error: 'E-Mail erforderlich.' });
    }
    await resendVerificationEmail(getAuthConfig(), email, verifyCallback(url.origin));
    return { resent: true, email };
  },
};
