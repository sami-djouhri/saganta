import {
  adressenAus,
  beziehungenAus,
  emailsAus,
  linksAus,
  telefoneAus,
  type AdressArt,
  type Beziehung,
  type Eintrag,
  type MailArt,
  type TelefonArt,
  type Verweis,
} from '#lib/mehrfach.ts';

const KDF_NAME = 'PBKDF2-SHA256';
const EINWURF_INFO = new TextEncoder().encode('saganta-kontakte-einwurf-v1');

export class SichtFehler extends Error {
  constructor(
    message: string,
    readonly art: 'kein-sicherer-kontext' | 'falscher-schluessel' | 'defekt',
  ) {
    super(message);
    this.name = 'SichtFehler';
  }
}

export function sichererKontext(): boolean {
  return typeof crypto !== 'undefined' && typeof crypto.subtle !== 'undefined';
}

function fordereKontext(): void {
  if (!sichererKontext()) {
    throw new SichtFehler(
      'Dieser Browser gibt die Verschlüsselung nicht frei. Verschlüsselte Kontakte brauchen die https-Adresse ' +
        '(kontakte.home.arpa), über eine nackte IP-Adresse geht es nicht.',
      'kein-sicherer-kontext',
    );
  }
}

export function inBase64(roh: ArrayBuffer | Uint8Array): string {
  const bytes = roh instanceof Uint8Array ? roh : new Uint8Array(roh);
  let text = '';
  const block = 0x8000;
  for (let i = 0; i < bytes.length; i += block) {
    text += String.fromCharCode(...bytes.subarray(i, i + block));
  }
  return btoa(text);
}

export function ausBase64(text: string): Uint8Array {
  const roh = atob(text);
  const bytes = new Uint8Array(roh.length);
  for (let i = 0; i < roh.length; i++) bytes[i] = roh.charCodeAt(i);
  return bytes;
}

const buf = (b: Uint8Array) => b as BufferSource;

// --- Tagebuch-Pakete -------------------------------------------------------

/** Was `GET /api/tresor` unter `tagebuch` liefert (Felder wie in apps/tagebuch). */
export interface TagebuchPakete {
  kdf: string;
  kdf_iterationen: number;
  salz_passphrase: string;
  wrap_passphrase: string;
  wrap_passphrase_iv: string;
  salz_wiederherstellung?: string;
  wrap_wiederherstellung?: string;
  wrap_wiederherstellung_iv?: string;
}

/** Was `GET /api/tresor` unter `kontakte` liefert und `PUT /api/tresor` erwartet. */
export interface KontaktPakete {
  kk_wrap: string;
  kk_iv: string;
  einwurf_pub: string;
  einwurf_priv: string;
  einwurf_priv_iv: string;
}

export interface Schluessel {
  kk: CryptoKey;
  einwurf: CryptoKey;
}

/** Notfallzettel auf Normalform, wortgleich zu apps/tagebuch/src/lib/krypto.ts. */
export function schluesselNormalisieren(eingabe: string): string {
  return eingabe
    .toUpperCase()
    .replace(/[\s-]/g, '')
    .replace(/[IL]/g, '1')
    .replace(/O/g, '0');
}

async function kek(geheimnis: string, salz: string, iterationen: number): Promise<CryptoKey> {
  const roh = await crypto.subtle.importKey(
    'raw',
    buf(new TextEncoder().encode(geheimnis)),
    'PBKDF2',
    false,
    ['deriveKey'],
  );
  return crypto.subtle.deriveKey(
    { name: 'PBKDF2', salt: buf(ausBase64(salz)), iterations: iterationen, hash: 'SHA-256' },
    roh,
    { name: 'AES-GCM', length: 256 },
    false,
    ['unwrapKey'],
  );
}

/**
 * Den Datenschlüssel des Tagebuchs öffnen, mit der Passphrase oder dem Notfallzettel.
 *
 * Er dient hier allein dazu, KK zu entpacken, und bleibt nicht auslesbar.
 */
export async function tagebuchOeffnen(
  pakete: TagebuchPakete,
  geheimnis: string,
  mitNotfallzettel = false,
): Promise<CryptoKey> {
  fordereKontext();
  if (pakete.kdf !== KDF_NAME) throw new SichtFehler(`Unbekanntes Verfahren ${pakete.kdf}`, 'defekt');
  const [salz, wrap, iv] = mitNotfallzettel
    ? [pakete.salz_wiederherstellung, pakete.wrap_wiederherstellung, pakete.wrap_wiederherstellung_iv]
    : [pakete.salz_passphrase, pakete.wrap_passphrase, pakete.wrap_passphrase_iv];
  if (!salz || !wrap || !iv) throw new SichtFehler('Dieser Tresor hat keinen Notfallzettel.', 'defekt');
  const k = await kek(mitNotfallzettel ? schluesselNormalisieren(geheimnis) : geheimnis, salz, pakete.kdf_iterationen);
  try {
    return await crypto.subtle.unwrapKey(
      'raw',
      buf(ausBase64(wrap)),
      k,
      { name: 'AES-GCM', iv: buf(ausBase64(iv)) },
      { name: 'AES-GCM', length: 256 },
      false,
      ['encrypt', 'decrypt'],
    );
  } catch {
    throw new SichtFehler(
      mitNotfallzettel ? 'Der Notfallzettel passt nicht.' : 'Die Passphrase passt nicht.',
      'falscher-schluessel',
    );
  }
}

async function aesOeffnen(schluessel: CryptoKey, iv: Uint8Array, c: Uint8Array): Promise<ArrayBuffer> {
  try {
    return await crypto.subtle.decrypt({ name: 'AES-GCM', iv: buf(iv) }, schluessel, buf(c));
  } catch {
    throw new SichtFehler('Lässt sich mit diesem Schlüssel nicht öffnen.', 'falscher-schluessel');
  }
}

/** KK und den privaten Einwurf-Schlüssel aus den Paketen des Dienstes holen. */
export async function kontaktSchluesselOeffnen(dek: CryptoKey, p: KontaktPakete): Promise<Schluessel> {
  const kkRoh = await aesOeffnen(dek, ausBase64(p.kk_iv), ausBase64(p.kk_wrap));
  const kk = await crypto.subtle.importKey('raw', kkRoh, 'AES-GCM', false, ['encrypt', 'decrypt']);
  new Uint8Array(kkRoh).fill(0);
  const pkcs8 = await aesOeffnen(kk, ausBase64(p.einwurf_priv_iv), ausBase64(p.einwurf_priv));
  const einwurf = await crypto.subtle.importKey('pkcs8', pkcs8, { name: 'ECDH', namedCurve: 'P-256' }, false, [
    'deriveBits',
  ]);
  new Uint8Array(pkcs8).fill(0);
  return { kk, einwurf };
}

export async function kontaktTresorAnlegen(dek: CryptoKey): Promise<{ pakete: KontaktPakete; schluessel: Schluessel }> {
  fordereKontext();
  const kkRoh = crypto.getRandomValues(new Uint8Array(32));
  const kkIv = crypto.getRandomValues(new Uint8Array(12));
  const kkWrap = await crypto.subtle.encrypt({ name: 'AES-GCM', iv: buf(kkIv) }, dek, buf(kkRoh));
  const kkWeg = await crypto.subtle.importKey('raw', buf(kkRoh), 'AES-GCM', false, ['encrypt']);
  const paar = await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
  const pkcs8 = await crypto.subtle.exportKey('pkcs8', paar.privateKey);
  const spki = await crypto.subtle.exportKey('spki', paar.publicKey);
  const privIv = crypto.getRandomValues(new Uint8Array(12));
  const privWrap = await crypto.subtle.encrypt({ name: 'AES-GCM', iv: buf(privIv) }, kkWeg, pkcs8);
  const pakete: KontaktPakete = {
    kk_wrap: inBase64(kkWrap),
    kk_iv: inBase64(kkIv),
    einwurf_pub: inBase64(spki),
    einwurf_priv: inBase64(privWrap),
    einwurf_priv_iv: inBase64(privIv),
  };
  kkRoh.fill(0);
  new Uint8Array(pkcs8).fill(0);
  return { pakete, schluessel: await kontaktSchluesselOeffnen(dek, pakete) };
}

// --- Chiffrat eines Kontakts -------------------------------------------------

export interface Jahrestag {
  bezeichnung: string;
  datum: string;
}


/** Inhalt eines Kontakts, so wie er verschlüsselt wird (Felder wie `sicht.KLARTEXT_FELDER`). */
export interface KontaktKlartext {
  name: string;
  telefon: string | null;
  email: string | null;
  adresse: string | null;
  gruppe: string | null;
  notiz: string | null;
  geburtstag: string | null;
  jahrestage: Jahrestag[];
  lat: number | null;
  lon: number | null;
  ort_genauigkeit: string | null;
  telefone: Eintrag<TelefonArt>[];
  emails: Eintrag<MailArt>[];
  adressen: Eintrag<AdressArt>[];
  links: Verweis[];
  beziehungen: Beziehung[];
  zusatz?: string | null;
  /**
   * Felder im Chiffrat, die dieses Web nicht kennt (von einer neueren App).
   * Sie gehen beim Speichern unverändert wieder hinein, statt still zu verschwinden.
   */
  rest?: Record<string, unknown>;
}

/** Was `klartextAus` selbst liest; alles andere landet in `rest`. */
const BEKANNT = new Set([
  'name', 'telefon', 'email', 'adresse', 'gruppe', 'notiz', 'geburtstag', 'jahrestage', 'lat', 'lon',
  'ort_genauigkeit', 'telefone', 'emails', 'adressen', 'links', 'beziehungen', 'zusatz',
]);

interface ChiffreForm {
  v: number;
  art: 'kk' | 'einwurf';
  iv: string;
  c: string;
  epk?: string;
}

async function einwurfSchluessel(einwurf: CryptoKey, epk: Uint8Array): Promise<CryptoKey> {
  const gegen = await crypto.subtle.importKey('raw', buf(epk), { name: 'ECDH', namedCurve: 'P-256' }, false, []);
  const geheimnis = await crypto.subtle.deriveBits({ name: 'ECDH', public: gegen }, einwurf, 256);
  const hkdf = await crypto.subtle.importKey('raw', geheimnis, 'HKDF', false, ['deriveKey']);
  return crypto.subtle.deriveKey(
    { name: 'HKDF', hash: 'SHA-256', salt: buf(epk), info: buf(EINWURF_INFO) },
    hkdf,
    { name: 'AES-GCM', length: 256 },
    false,
    ['decrypt'],
  );
}

/** Ein Chiffrat (`kk` oder `einwurf`) öffnen; liefert das JSON darin. */
export async function chiffreOeffnen<T = unknown>(chiffre: string, s: Schluessel): Promise<T> {
  fordereKontext();
  let form: ChiffreForm;
  try {
    form = JSON.parse(chiffre) as ChiffreForm;
  } catch {
    throw new SichtFehler('Chiffrat ist kein JSON.', 'defekt');
  }
  if (form.v !== 1) throw new SichtFehler(`Unbekannte Fassung ${form.v}`, 'defekt');
  const schluessel =
    form.art === 'einwurf' && form.epk ? await einwurfSchluessel(s.einwurf, ausBase64(form.epk)) : s.kk;
  const klar = await aesOeffnen(schluessel, ausBase64(form.iv), ausBase64(form.c));
  return JSON.parse(new TextDecoder().decode(klar)) as T;
}

const text = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);
const zahl = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);

/** Längste Unterscheidung; wie `Kontaktsicht.ZUSATZ_MAX` in der App. */
export const ZUSATZ_MAX = 60;

function zusatzAus(v: unknown): { zusatz?: string } {
  const z = typeof v === 'string' ? v.trim().slice(0, ZUSATZ_MAX) : '';
  return z ? { zusatz: z } : {};
}

/** Unbekanntes JSON in einen Klartext. Fehlende Felder werden leer, statt den Kontakt für kaputt zu erklären. */
export function klartextAus(d: Record<string, unknown>): KontaktKlartext {
  const jahrestage = Array.isArray(d.jahrestage)
    ? (d.jahrestage as Record<string, unknown>[])
        .filter((j) => j && typeof j.bezeichnung === 'string' && typeof j.datum === 'string')
        .map((j) => ({ bezeichnung: j.bezeichnung as string, datum: j.datum as string }))
    : [];
  return {
    name: typeof d.name === 'string' ? d.name : '',
    telefon: text(d.telefon),
    email: text(d.email),
    adresse: text(d.adresse),
    gruppe: text(d.gruppe),
    notiz: text(d.notiz),
    geburtstag: text(d.geburtstag),
    jahrestage,
    lat: zahl(d.lat),
    lon: zahl(d.lon),
    ort_genauigkeit: text(d.ort_genauigkeit),
    telefone: telefoneAus(d.telefone),
    emails: emailsAus(d.emails),
    adressen: adressenAus(d.adressen),
    links: linksAus(d.links),
    beziehungen: beziehungenAus(d.beziehungen),
    ...zusatzAus(d.zusatz),
    ...restAus(d),
  };
}

function restAus(d: Record<string, unknown>): { rest?: Record<string, unknown> } {
  const rest: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(d)) if (!BEKANNT.has(k)) rest[k] = v;
  return Object.keys(rest).length ? { rest } : {};
}

export async function kontaktOeffnen(chiffre: string, s: Schluessel): Promise<KontaktKlartext> {
  return klartextAus(await chiffreOeffnen<Record<string, unknown>>(chiffre, s));
}

/** Beliebiges JSON mit KK verschlüsseln (`art: kk`). */
export async function chiffreSchreiben(klar: unknown, s: Schluessel): Promise<string> {
  fordereKontext();
  // Jedes Chiffrat bekommt einen eigenen IV; bei GCM wäre ein zweites Mal
  // derselbe der Verlust der Vertraulichkeit.
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const c = await crypto.subtle.encrypt(
    { name: 'AES-GCM', iv: buf(iv) },
    s.kk,
    buf(new TextEncoder().encode(JSON.stringify(klar))),
  );
  return JSON.stringify({ v: 1, art: 'kk', iv: inBase64(iv), c: inBase64(c) });
}

export function kontaktVerschluesseln(klar: KontaktKlartext, s: Schluessel): Promise<string> {
  const { rest, ...felder } = klar;
  // Unbekanntes zuerst, damit kein fremdes Feld ein eigenes überschreibt.
  return chiffreSchreiben({ ...(rest ?? {}), ...felder }, s);
}
