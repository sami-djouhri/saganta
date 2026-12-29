import type { Anstehend, Kontakt } from '#lib/typen.ts';
import { listenVon } from '#lib/mehrfach.ts';
import { anzeigeName } from '#lib/anzeige.ts';
import type { KontaktKlartext } from './krypto';

/** Ein Kontakt, wie die Seiten ihn zeigen: offen, entschlüsselt oder gesperrt. */
export type KontaktSicht = Kontakt & { gesperrt: boolean };

export const GESPERRT_NAME = 'Verschlüsselt';

/** Klartext und Verwaltungsfelder des Dienstes zu einer Ansicht zusammenführen. */
export function ansicht(k: Kontakt, klar: KontaktKlartext | null | undefined): KontaktSicht {
  if (!k.privat) return { ...k, gesperrt: false };
  if (!klar) return { ...k, name: GESPERRT_NAME, gesperrt: true };
  return {
    ...k,
    ...klar,
    ...listenVon(klar),
    // Der Ort gilt als gefunden, wenn er im Chiffrat steht; „noch nicht gesucht“
    // gibt es bei verschlüsselten Kontakten nicht (gesucht wird beim Speichern).
    ort_stand: klar.lat !== null ? (klar.ort_genauigkeit === 'hand' ? 'hand' : 'gefunden') : klar.adresse ? 'nicht_gefunden' : null,
    gesperrt: false,
  };
}

/** `MM-TT` aus `JJJJ-MM-TT`, sonst `null`. */
function md(iso: string | null | undefined): string | null {
  const m = iso ? /^\d{4}-(\d{2})-(\d{2})$/.exec(iso) : null;
  return m ? `${m[1]}-${m[2]}` : null;
}

/** Was der Kalender von einem verschlüsselten Kontakt bekommt: Monat und Tag, ohne Jahr und Namen. */
export function spiegelAus(klar: Pick<KontaktKlartext, 'geburtstag' | 'jahrestage'>): { art: 'geburtstag' | 'jahrestag'; md: string }[] {
  const zeilen: { art: 'geburtstag' | 'jahrestag'; md: string }[] = [];
  const g = md(klar.geburtstag);
  if (g) zeilen.push({ art: 'geburtstag', md: g });
  for (const j of klar.jahrestage) {
    const t = md(j.datum);
    if (t) zeilen.push({ art: 'jahrestag', md: t });
  }
  return zeilen;
}

function schaltjahr(jahr: number): boolean {
  return (jahr % 4 === 0 && jahr % 100 !== 0) || jahr % 400 === 0;
}

/** Der Tag im angegebenen Jahr; der 29. Februar fällt sonst auf den 28. (wie `tage.im_jahr`). */
function imJahr(monat: number, tag: number, jahr: number): Date {
  if (monat === 2 && tag === 29 && !schaltjahr(jahr)) return new Date(Date.UTC(jahr, 1, 28));
  return new Date(Date.UTC(jahr, monat - 1, tag));
}

const TAG_MS = 86_400_000;

/**
 * Geburtstage und Jahrestage der nächsten `tage` Tage, heute zuerst, dieselbe
 * Regel wie `GET /api/anstehend` im Dienst. `heute` ist ein Kalenderdatum (JJJJ-MM-TT).
 */
export function anstehendAus(kontakte: KontaktSicht[], heute: string, tage = 30): Anstehend[] {
  const [hj, hm, ht] = heute.split('-').map(Number);
  const h = Date.UTC(hj!, hm! - 1, ht!);
  const ergebnis: Anstehend[] = [];
  for (const k of kontakte) {
    if (k.gesperrt) continue;
    const eintraege: { art: 'geburtstag' | 'jahrestag'; bezeichnung: string; datum: string }[] = [];
    if (k.geburtstag) eintraege.push({ art: 'geburtstag', bezeichnung: 'Geburtstag', datum: k.geburtstag });
    for (const j of k.jahrestage) eintraege.push({ art: 'jahrestag', bezeichnung: j.bezeichnung, datum: j.datum });
    for (const e of eintraege) {
      const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(e.datum);
      if (!m) continue;
      const [j, mo, t] = [Number(m[1]), Number(m[2]), Number(m[3])];
      let naechst = imJahr(mo, t, hj!);
      if (naechst.getTime() < h) naechst = imJahr(mo, t, hj! + 1);
      const inTagen = Math.round((naechst.getTime() - h) / TAG_MS);
      if (inTagen >= tage || naechst.getUTCFullYear() < j) continue;
      ergebnis.push({
        kontakt_id: k.id,
        name: anzeigeName(k),
        art: e.art,
        bezeichnung: e.bezeichnung,
        datum: naechst.toISOString().slice(0, 10),
        in_tagen: inTagen,
        zahl: naechst.getUTCFullYear() - j,
      });
    }
  }
  return ergebnis.sort((a, b) => a.in_tagen - b.in_tagen || a.name.toLowerCase().localeCompare(b.name.toLowerCase()));
}

/** Alle Gruppen, ohne Doppel, nach Name. */
export function gruppenAus(kontakte: KontaktSicht[]): string[] {
  const alle = new Set<string>();
  for (const k of kontakte) if (k.gruppe && !k.gesperrt) alle.add(k.gruppe);
  return [...alle].sort((a, b) => a.toLowerCase().localeCompare(b.toLowerCase()));
}

/** Nach Name sortiert, gesperrte ans Ende. */
export function sortiert(kontakte: KontaktSicht[]): KontaktSicht[] {
  return [...kontakte].sort(
    (a, b) => Number(a.gesperrt) - Number(b.gesperrt) || a.name.toLowerCase().localeCompare(b.name.toLowerCase()),
  );
}

/**
 * Der Klartext zum Speichern: Formularfelder plus der Ort. Der bisherige Punkt
 * bleibt, solange die Adresse gleich ist; eine geänderte Adresse wird neu gesucht
 * (`ortNeu`), eine geleerte löscht den Punkt.
 */
export function klartextZumSpeichern(
  felder: Omit<KontaktKlartext, 'lat' | 'lon' | 'ort_genauigkeit'>,
  vorher: (Pick<KontaktKlartext, 'adresse' | 'lat' | 'lon' | 'ort_genauigkeit'> & { rest?: Record<string, unknown> }) | null,
): { klar: KontaktKlartext; ortSuchen: boolean } {
  const gleich = (vorher?.adresse ?? null) === (felder.adresse ?? null);
  // Felder einer neueren App, die dieses Web nicht kennt, bleiben erhalten.
  const rest = vorher?.rest ? { rest: vorher.rest } : {};
  if (gleich && vorher) {
    return { klar: { ...felder, ...rest, lat: vorher.lat, lon: vorher.lon, ort_genauigkeit: vorher.ort_genauigkeit }, ortSuchen: false };
  }
  return { klar: { ...felder, ...rest, lat: null, lon: null, ort_genauigkeit: null }, ortSuchen: Boolean(felder.adresse) };
}
