
export type TelefonArt = 'mobil' | 'privat' | 'arbeit' | 'sonst';
export type MailArt = 'privat' | 'arbeit' | 'sonst';
export type AdressArt = 'wohnung' | 'arbeit' | 'sonst';

export interface Eintrag<A extends string = string> {
  art: A;
  wert: string;
}

export interface Verweis {
  bezeichnung: string;
  url: string;
}

export interface Beziehung {
  art: string;
  kontakt_id: string | null;
  name: string;
}

/** Stand der Felder, den dieses Web kennt (`schemas.FELDER_STAND` im Dienst). */
export const FELDER_STAND = 2;

export const TELEFON_ARTEN: Record<TelefonArt, string> = { mobil: 'Mobil', privat: 'Privat', arbeit: 'Arbeit', sonst: 'Telefon' };
export const MAIL_ARTEN: Record<MailArt, string> = { privat: 'Privat', arbeit: 'Arbeit', sonst: 'E-Mail' };
export const ADRESS_ARTEN: Record<AdressArt, string> = { wohnung: 'Wohnung', arbeit: 'Arbeit', sonst: 'Adresse' };

/** Vorschläge für die Beziehung; frei wählbar bleibt sie trotzdem. */
export const BEZIEHUNGEN_VORSCHLAG = [
  'Partner', 'Partnerin', 'Mutter', 'Vater', 'Schwester', 'Bruder', 'Tochter', 'Sohn',
  'Oma', 'Opa', 'Freund', 'Freundin', 'Kollege', 'Kollegin', 'Chef', 'Chefin', 'Nachbar', 'Nachbarin',
];

function art<A extends string>(v: unknown, erlaubt: Record<A, string>, vorgabe: A): A {
  return typeof v === 'string' && v in erlaubt ? (v as A) : vorgabe;
}

function eintraege<A extends string>(v: unknown, erlaubt: Record<A, string>, max: number): Eintrag<A>[] {
  if (!Array.isArray(v)) return [];
  const aus: Eintrag<A>[] = [];
  for (const e of v as Record<string, unknown>[]) {
    const wert = e && typeof e.wert === 'string' ? e.wert.trim().slice(0, max) : '';
    if (wert) aus.push({ art: art(e.art, erlaubt, 'sonst' as A), wert });
  }
  return aus;
}

export const telefoneAus = (v: unknown) => eintraege(v, TELEFON_ARTEN, 50).slice(0, 10);
export const emailsAus = (v: unknown) => eintraege(v, MAIL_ARTEN, 300).slice(0, 10);
export const adressenAus = (v: unknown) => eintraege(v, ADRESS_ARTEN, 300).slice(0, 5);

/** Nur http(s): ein `javascript:`-Link wäre in einem `href` ausführbarer Code. */
export function sichereUrl(url: string): string | null {
  const u = url.trim();
  if (!u || /\s/.test(u)) return null;
  if (/^https?:\/\//i.test(u)) return u.slice(0, 500);
  // „example.org“ ohne Schema: als https verstehen, wie es jeder Browser täte.
  if (/^[\w.-]+\.[a-z]{2,}(\/\S*)?$/i.test(u)) return `https://${u}`.slice(0, 500);
  return null;
}

export function linksAus(v: unknown): Verweis[] {
  if (!Array.isArray(v)) return [];
  const aus: Verweis[] = [];
  for (const e of v as Record<string, unknown>[]) {
    const url = e && typeof e.url === 'string' ? sichereUrl(e.url) : null;
    if (url) aus.push({ bezeichnung: typeof e.bezeichnung === 'string' ? e.bezeichnung.trim().slice(0, 80) : '', url });
  }
  return aus.slice(0, 10);
}

export function beziehungenAus(v: unknown): Beziehung[] {
  if (!Array.isArray(v)) return [];
  const aus: Beziehung[] = [];
  for (const e of v as Record<string, unknown>[]) {
    if (!e) continue;
    const a = typeof e.art === 'string' ? e.art.trim().slice(0, 60) : '';
    const id = typeof e.kontakt_id === 'string' && e.kontakt_id ? e.kontakt_id.slice(0, 36) : null;
    const name = typeof e.name === 'string' ? e.name.trim().slice(0, 200) : '';
    if (a && (id || name)) aus.push({ art: a, kontakt_id: id, name });
  }
  return aus.slice(0, 30);
}

/** Welcher Eintrag das Einzelfeld stellt: bei Adressen die erste Wohnung, sonst der erste. */
export function erster(liste: Eintrag[], adressen = false): string | null {
  if (adressen) {
    const w = liste.find((e) => e.art === 'wohnung');
    if (w) return w.wert;
  }
  return liste[0]?.wert ?? null;
}

interface MitListen {
  telefon: string | null;
  email: string | null;
  adresse: string | null;
  telefone?: unknown;
  emails?: unknown;
  adressen?: unknown;
  links?: unknown;
  beziehungen?: unknown;
}

export interface Listen {
  telefone: Eintrag<TelefonArt>[];
  emails: Eintrag<MailArt>[];
  adressen: Eintrag<AdressArt>[];
  links: Verweis[];
  beziehungen: Beziehung[];
}

/** Listen eines Kontakts; ein Altbestand mit nur dem Einzelfeld ergibt einen Eintrag. */
export function listenVon(k: MitListen): Listen {
  const telefone = telefoneAus(k.telefone);
  const emails = emailsAus(k.emails);
  const adressen = adressenAus(k.adressen);
  return {
    telefone: telefone.length ? telefone : k.telefon ? [{ art: 'sonst', wert: k.telefon }] : [],
    emails: emails.length ? emails : k.email ? [{ art: 'sonst', wert: k.email }] : [],
    adressen: adressen.length ? adressen : k.adresse ? [{ art: 'wohnung', wert: k.adresse }] : [],
    links: linksAus(k.links),
    beziehungen: beziehungenAus(k.beziehungen),
  };
}

/** Einzelfelder aus den Listen, wie der Dienst sie bildet. */
export function einzelfelder(l: Pick<Listen, 'telefone' | 'emails' | 'adressen'>) {
  return { telefon: erster(l.telefone), email: erster(l.emails), adresse: erster(l.adressen, true) };
}

/** Wer auf diesen Kontakt zeigt („ist Schwester von …“), aus den Beziehungen der anderen. */
export function gegenrichtung(
  id: string,
  kontakte: { id: string; name: string; gesperrt?: boolean; beziehungen?: Beziehung[] }[],
): { von: string; name: string; art: string }[] {
  const aus: { von: string; name: string; art: string }[] = [];
  for (const k of kontakte) {
    if (k.id === id || k.gesperrt) continue;
    for (const b of k.beziehungen ?? []) if (b.kontakt_id === id) aus.push({ von: k.id, name: k.name, art: b.art });
  }
  return aus.sort((a, b) => a.name.localeCompare(b.name));
}
