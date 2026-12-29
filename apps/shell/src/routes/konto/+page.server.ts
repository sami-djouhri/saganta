import { SHELL_API_BASE_URL } from '$app/env/private';
import { fail, redirect } from '@sveltejs/kit';
import {
  changePassword,
  applySetCookies,
  hatFreigabe,
  loescheFreigabe,
  pruefePasswort,
  setzeFreigabe,
} from '@saganta/auth';
import {
  backendSecret,
  shellApiFetch,
  shellApiToken,
  type ShellApiLoeschantrag,
} from '#lib/shell-api.ts';
import { getAuthConfig } from '#lib/server/auth.ts';
import type { Actions, PageServerLoad } from './$types';

/**
 * Der Loeschantrag liegt in shell-api. Ohne SHELL_API_BASE_URL oder bei einer
 * Stoerung kommt `null`, und die Seite sagt das, statt einen Knopf anzubieten,
 * der beim Klick scheitert.
 */
async function antragAbruf(
  user: NonNullable<App.Locals['user']>,
  init: RequestInit = {},
): Promise<ShellApiLoeschantrag | null> {
  if (!SHELL_API_BASE_URL) return null;
  const token = shellApiToken(user, backendSecret());
  return shellApiFetch<ShellApiLoeschantrag>(SHELL_API_BASE_URL, '/api/loeschantrag', token, fetch, init);
}

export const load: PageServerLoad = async ({ locals, cookies }) => {
  if (!locals.user) throw redirect(303, '/login?next=/konto');

  const freigegeben = hatFreigabe(cookies, locals.user.sub, backendSecret());
  let loeschantrag: ShellApiLoeschantrag | null = null;
  if (freigegeben) {
    loeschantrag = await antragAbruf(locals.user).catch(() => null);
  }

  return {
    loeschantrag,
    // Ob die zweite Tuer offen ist, entscheidet der Server. Die Seite zeigt
    // danach entweder die Passwortabfrage oder das Konto, aber die Aktionen
    // pruefen es unabhaengig davon noch einmal selbst: eine Oberflaeche, die
    // etwas nicht anzeigt, hat es nicht verboten.
    freigegeben,
    konto: {
      email: locals.user.email,
      name: locals.user.name ?? null,
    },
  };
};

export const actions: Actions = {
  /** Zweite Tuer: Passwort erneut eingeben. */
  freischalten: async ({ request, locals, cookies, url }) => {
    if (!locals.user) return fail(401, { fehler: 'Nicht angemeldet.' });

    const daten = await request.formData();
    const passwort = String(daten.get('passwort') ?? '');
    if (!passwort) return fail(400, { fehler: 'Bitte das Passwort eingeben.' });

    const ergebnis = await pruefePasswort(getAuthConfig(), locals.user.email, passwort);
    if (!ergebnis.ok) {
      return fail(400, { fehler: ergebnis.fehler ?? 'Passwort stimmt nicht.' });
    }

    setzeFreigabe(cookies, locals.user.sub, backendSecret(), url.protocol === 'https:');
    throw redirect(303, '/konto');
  },

  /** Freigabe von Hand zurueckziehen (Knopf „Konto wieder sperren"). */
  sperren: async ({ cookies }) => {
    loescheFreigabe(cookies);
    throw redirect(303, '/konto');
  },

  /**
   * Loeschantrag stellen. Geloescht wird erst nach der Bedenkzeit auf dem Wirt
   * (interne Notiz), hier entsteht nur der Antrag.
   */
  loeschantragStellen: async ({ request, locals, cookies }) => {
    if (!locals.user) return fail(401, { loeschFehler: 'Nicht angemeldet.' });
    if (!hatFreigabe(cookies, locals.user.sub, backendSecret())) {
      return fail(403, { loeschFehler: 'Bitte zuerst das Passwort eingeben.' });
    }
    const daten = await request.formData();
    const bestaetigung = String(daten.get('bestaetigung') ?? '');
    if (bestaetigung.trim().toUpperCase() !== 'KONTO LOESCHEN') {
      return fail(400, { loeschFehler: 'Bitte zur Bestätigung KONTO LOESCHEN eintippen.' });
    }
    try {
      await antragAbruf(locals.user, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ bestaetigung }),
      });
    } catch (e) {
      return fail(502, { loeschFehler: `Antrag nicht gespeichert: ${(e as Error).message}` });
    }
    throw redirect(303, '/konto');
  },

  loeschantragZuruecknehmen: async ({ locals, cookies }) => {
    if (!locals.user) return fail(401, { loeschFehler: 'Nicht angemeldet.' });
    if (!hatFreigabe(cookies, locals.user.sub, backendSecret())) {
      return fail(403, { loeschFehler: 'Bitte zuerst das Passwort eingeben.' });
    }
    try {
      await antragAbruf(locals.user, { method: 'DELETE' });
    } catch (e) {
      return fail(502, { loeschFehler: `Zurücknehmen fehlgeschlagen: ${(e as Error).message}` });
    }
    throw redirect(303, '/konto');
  },

  passwortAendern: async ({ request, locals, cookies, url }) => {
    if (!locals.user) return fail(401, { pwFehler: 'Nicht angemeldet.' });
    // Zweite Pruefung, unabhaengig von dem, was die Seite anzeigt. Ein
    // Formular laesst sich auch ohne die Oberflaeche abschicken.
    if (!hatFreigabe(cookies, locals.user.sub, backendSecret())) {
      return fail(403, { pwFehler: 'Bitte zuerst das Passwort eingeben.' });
    }

    const daten = await request.formData();
    const aktuell = String(daten.get('aktuellesPasswort') ?? '');
    const neu = String(daten.get('neuesPasswort') ?? '');
    const bestaetigung = String(daten.get('bestaetigung') ?? '');

    if (!aktuell || !neu) return fail(400, { pwFehler: 'Bitte beide Passwoerter angeben.' });
    if (neu.length < 8) {
      return fail(400, { pwFehler: 'Das neue Passwort braucht mindestens 8 Zeichen.' });
    }
    if (neu !== bestaetigung) {
      return fail(400, { pwFehler: 'Die Wiederholung stimmt nicht mit dem neuen Passwort ueberein.' });
    }
    if (neu === aktuell) {
      return fail(400, { pwFehler: 'Das neue Passwort ist dasselbe wie das alte.' });
    }

    const ergebnis = await changePassword(
      getAuthConfig(),
      request.headers.get('cookie') ?? '',
      aktuell,
      neu,
      true, // alle anderen Sitzungen beenden
    );
    if (!ergebnis.ok) {
      return fail(400, { pwFehler: ergebnis.error ?? 'Passwort aendern fehlgeschlagen.' });
    }

    applySetCookies(cookies, ergebnis.setCookies, url.host);
    // Freigabe danach zurueckziehen. Wer das Passwort gewechselt hat, hat
    // seinen Kontobesuch erledigt; ein weiter offener Bereich waere eine
    // Bequemlichkeit ohne Gegenwert.
    loescheFreigabe(cookies);

    throw redirect(303, '/konto?pwOk=1');
  },
};
