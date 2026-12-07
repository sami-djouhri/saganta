/**
 * Welche Raeume der Auth-Service als Weiterleitungsziel gelten laesst.
 *
 * Eigene Datei, damit es pruefbar ist: `auth.ts` baut beim Import den
 * Postgres-Pool auf und verlangt `DATABASE_URL`, ein Test koennte es dort also
 * nur mit einer echten Datenbank anfassen.
 */

/**
 * Die Raeume, in denen man sich anmelden kann, abgeleitet aus `AUTH_LOGIN_URLS`.
 *
 * Form wie in `packages/auth` `leseLoginUrls`: `domain=https://host/login`,
 * mehrere durch Komma. Hier zaehlt nur der Origin der Adresse.
 *
 * Ein unbrauchbarer Eintrag wird uebergangen statt den Start zu verhindern --
 * dieselbe Linie wie `leseLoginUrls`: eine kaputte Zusatzangabe darf die
 * Anmeldung im Hauptraum nicht mitreissen.
 */
export function loginRaeume(roh: string | undefined): string[] {
  const raeume: string[] = [];
  for (const teil of (roh ?? '').split(',')) {
    const stelle = teil.indexOf('=');
    if (stelle < 1) continue;
    try {
      raeume.push(new URL(teil.slice(stelle + 1).trim()).origin);
    } catch {
      // uebergangen, siehe oben
    }
  }
  return raeume;
}

export function vertrauteZiele(
  eingetragen: string | undefined,
  loginUrls: string | undefined,
  cookieDomain: string,
): string[] {
  // Ohne Cookie-Domaene gaebe die Vorlage `https://` ergeben, also Unsinn.
  // Dann bleibt die Liste leer, und better-auth vertraut nur der eigenen baseURL.
  const basis = eingetragen ?? (cookieDomain ? `https://${cookieDomain}` : '');
  return [
    ...new Set([...basis.split(',').map((o) => o.trim()), ...loginRaeume(loginUrls)].filter(Boolean)),
  ];
}
