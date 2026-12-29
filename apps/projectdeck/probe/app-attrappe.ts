/** `$app/forms` und `$app/state` fuer die Probe: nichts wird abgeschickt. */

export function enhance() {
  return { destroy() {} };
}

export const page = { url: new URL(`https://projectdeck.home.arpa/projekte/probe${location.hash}`) };

/** `$app/navigation` fuer den FehlerZustand: Neuladen wartet nur kurz. */
export function invalidateAll(): Promise<void> {
  return new Promise((r) => setTimeout(r, 400));
}
