import { kontaktAus } from '#lib/formular.ts';
import { FELDER_STAND } from '#lib/mehrfach.ts';
import type { Kontakt, TerminVerweis } from '#lib/typen.ts';
import { klartextZumSpeichern, spiegelAus, type KontaktSicht } from './kontakt';
import { kontaktVerschluesseln, ZUSATZ_MAX, type KontaktKlartext } from './krypto';
import { tresor } from './tresor.svelte';

export class SpeichernFehler extends Error {}

async function fehlertext(r: Response): Promise<string> {
  const text = await r.text().catch(() => '');
  try {
    return String((JSON.parse(text) as { message?: unknown }).message ?? text);
  } catch {
    return text || `Fehler ${r.status}`;
  }
}

/** Punkt zur Adresse; `null`, wenn die Suche nichts weiss oder nicht antwortet. */
async function ortSuchen(adresse: string): Promise<Pick<KontaktKlartext, 'lat' | 'lon' | 'ort_genauigkeit'> | null> {
  try {
    const r = await fetch('/orte/aufloesen', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ adresse }),
    });
    if (!r.ok) return null;
    const f = (await r.json()) as { gefunden: boolean; lat?: number; lon?: number; genauigkeit?: string };
    return f.gefunden && typeof f.lat === 'number' && typeof f.lon === 'number'
      ? { lat: f.lat, lon: f.lon, ort_genauigkeit: f.genauigkeit ?? null }
      : null;
  } catch {
    return null;
  }
}

/**
 * Anlegen (`vorher = null`) oder aendern. Gibt den gespeicherten Kontakt zurueck.
 * `termine` setzt die Terminverweise mit (beim Zusammenfuehren zweier Kontakte);
 * fehlt es, bleiben sie, wie sie sind.
 */
export async function verschluesseltSpeichern(
  fd: FormData,
  vorher: KontaktSicht | null,
  termine?: TerminVerweis[],
): Promise<Kontakt> {
  const schluessel = tresor.aktiv;
  if (!schluessel) throw new SpeichernFehler('Die Kontakte sind gesperrt. Bitte oben entsperren.');
  const felder = kontaktAus(fd);
  if (!felder.name) throw new SpeichernFehler('Ein Name fehlt.');
  const { klar, ortSuchen: suchen } = klartextZumSpeichern(felder, vorher);
  // Der Zusatz steht nur im Chiffrat. Ohne Feld im Formular (vCard, ältere Wege) bleibt der bisherige.
  const zusatz = fd.has('zusatz') ? String(fd.get('zusatz') ?? '').trim().slice(0, ZUSATZ_MAX) : (vorher?.zusatz ?? '');
  if (zusatz) klar.zusatz = zusatz;
  else delete klar.zusatz;
  if (suchen && klar.adresse) Object.assign(klar, await ortSuchen(klar.adresse));
  const rumpf = {
    chiffre: await kontaktVerschluesseln(klar, schluessel),
    spiegel: spiegelAus(klar),
    felder_stand: FELDER_STAND,
    ...(termine ? { termine } : {}),
  };
  const r = await fetch(vorher ? `/api/kontakte/${encodeURIComponent(vorher.id)}` : '/api/kontakte', {
    method: vorher ? 'PATCH' : 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(rumpf),
  });
  if (!r.ok) throw new SpeichernFehler(await fehlertext(r));
  return (await r.json()) as Kontakt;
}
