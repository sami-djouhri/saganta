/** `use:enhance` ohne SvelteKit: tut nichts, die Probe schickt nichts ab. */
export function enhance() {
  return { destroy() {} };
}

/** `$app/state` fuer den Termin-Editor: nur die Adresse wird gelesen. */
export const page = { url: new URL('https://calendar.home.arpa/') };

/** `$app/navigation` fuer den FehlerZustand: Neuladen wartet nur kurz. */
export function invalidateAll(): Promise<void> {
  return new Promise((r) => setTimeout(r, 400));
}
