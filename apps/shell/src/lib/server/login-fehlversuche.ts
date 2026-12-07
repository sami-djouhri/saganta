
const FENSTER_MS = 15 * 60_000;
/** Ab so vielen Fehlversuchen im Fenster gilt Stufe 1 bzw. 2. */
const SCHWELLE_STUFE_1 = 3;
const SCHWELLE_STUFE_2 = 6;
const HOECHSTENS_EINTRAEGE = 50_000;

interface Eintrag {
  anzahl: number;
  seit: number;
}

const stand = new Map<string, Eintrag>();

function lesen(schluessel: string, jetzt: number): number {
  const e = stand.get(schluessel);
  if (!e) return 0;
  if (jetzt - e.seit > FENSTER_MS) {
    stand.delete(schluessel);
    return 0;
  }
  return e.anzahl;
}

function zaehlen(schluessel: string, jetzt: number): void {
  const e = stand.get(schluessel);
  if (!e || jetzt - e.seit > FENSTER_MS) {
    if (stand.size >= HOECHSTENS_EINTRAEGE) aufraeumen(jetzt);
    stand.set(schluessel, { anzahl: 1, seit: jetzt });
    return;
  }
  e.anzahl += 1;
}

function aufraeumen(jetzt: number): void {
  for (const [k, e] of Array.from(stand.entries())) {
    if (jetzt - e.seit > FENSTER_MS) stand.delete(k);
  }
  // Immer noch voll (Flut aus vielen Quellen): aelteste Haelfte verwerfen.
  if (stand.size >= HOECHSTENS_EINTRAEGE) {
    const alt = Array.from(stand.keys()).slice(0, Math.floor(HOECHSTENS_EINTRAEGE / 2));
    for (const k of alt) stand.delete(k);
  }
}

export function stufeAusAnzahl(anzahl: number): number {
  if (anzahl >= SCHWELLE_STUFE_2) return 2;
  if (anzahl >= SCHWELLE_STUFE_1) return 1;
  return 0;
}

/** Welche Captcha-Stufe der naechste Versuch fuer diese Eingabe braucht. */
export function noetigeStufe(konto: string, ip: string, jetzt = Date.now()): number {
  return stufeAusAnzahl(Math.max(lesen(`k:${konto}`, jetzt), lesen(`i:${ip}`, jetzt)));
}

export function fehlversuch(konto: string, ip: string, jetzt = Date.now()): void {
  zaehlen(`k:${konto}`, jetzt);
  zaehlen(`i:${ip}`, jetzt);
}

/**
 * Nach erfolgreicher Anmeldung: das Konto ist wieder frei. Der IP-Zaehler
 * bleibt, sonst koennte jemand mit einem eigenen Konto zwischendurch die
 * Erschwernis fuer seine Rateversuche gegen fremde Konten loeschen.
 */
export function erfolg(konto: string): void {
  stand.delete(`k:${konto}`);
}

/** Nur fuer Proben. */
export function _zuruecksetzen(): void {
  stand.clear();
}
