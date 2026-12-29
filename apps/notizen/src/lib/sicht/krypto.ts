
const KDF_NAME = 'PBKDF2-SHA256';
const EINWURF_INFO = new TextEncoder().encode('saganta-notizen-einwurf-v1');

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
      'Dieser Browser gibt die Verschlüsselung nicht frei. Private Notizen brauchen die https-Adresse ' +
        '(notizen.home.arpa), über eine nackte IP-Adresse geht es nicht.',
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

/** Was `GET /api/tresor` unter `notizen` liefert und `PUT /api/tresor` erwartet. */
export interface NotizPakete {
  nk_wrap: string;
  nk_iv: string;
  einwurf_pub: string;
  einwurf_priv: string;
  einwurf_priv_iv: string;
}

export interface Schluessel {
  nk: CryptoKey;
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

async function kek(
  geheimnis: string,
  salz: string,
  iterationen: number,
  zwecke: KeyUsage[] = ['unwrapKey'],
): Promise<CryptoKey> {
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
    zwecke,
  );
}

/**
 * Den Datenschlüssel des Tagebuchs öffnen, mit der Passphrase oder dem Notfallzettel.
 *
 * Er dient hier allein dazu, NK zu entpacken, und bleibt nicht auslesbar.
 */
export async function tagebuchOeffnen(
  pakete: TagebuchPakete,
  geheimnis: string,
  mitNotfallzettel = false,
  auslesbar = false,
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
      auslesbar,
      ['encrypt', 'decrypt'],
    );
  } catch {
    throw new SichtFehler(
      mitNotfallzettel ? 'Der Notfallzettel passt nicht.' : 'Die Passphrase passt nicht.',
      'falscher-schluessel',
    );
  }
}

/** Was `POST /tresor/passphrase` erwartet: nur der Passphrase-Zweig. */
export interface PassphrasePaket {
  kdf: string;
  kdf_iterationen: number;
  salz_passphrase: string;
  wrap_passphrase: string;
  wrap_passphrase_iv: string;
}

export const MINDESTLAENGE_PASSPHRASE = 12;
const KDF_ITERATIONEN_MIN = 310_000;

export async function passphraseNeuVerpacken(
  pakete: TagebuchPakete,
  geheimnis: string,
  mitNotfallzettel: boolean,
  neuePassphrase: string,
): Promise<PassphrasePaket> {
  fordereKontext();
  if (neuePassphrase.length < MINDESTLAENGE_PASSPHRASE) {
    throw new SichtFehler(`Die neue Passphrase braucht mindestens ${MINDESTLAENGE_PASSPHRASE} Zeichen.`, 'defekt');
  }
  const dek = await tagebuchOeffnen(pakete, geheimnis, mitNotfallzettel, true);
  const iterationen = Math.max(KDF_ITERATIONEN_MIN, pakete.kdf_iterationen);
  const salz = inBase64(crypto.getRandomValues(new Uint8Array(16)));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const k = await kek(neuePassphrase, salz, iterationen, ['wrapKey']);
  const wrap = await crypto.subtle.wrapKey('raw', dek, k, { name: 'AES-GCM', iv: buf(iv) });
  const paket: PassphrasePaket = {
    kdf: KDF_NAME,
    kdf_iterationen: iterationen,
    salz_passphrase: salz,
    wrap_passphrase: inBase64(wrap),
    wrap_passphrase_iv: inBase64(iv),
  };
  const probe = await tagebuchOeffnen({ ...pakete, ...paket }, neuePassphrase, false, true);
  const [a, b] = await Promise.all([crypto.subtle.exportKey('raw', dek), crypto.subtle.exportKey('raw', probe)]);
  if (inBase64(a) !== inBase64(b)) throw new SichtFehler('Das neue Paket öffnet nicht denselben Schlüssel.', 'defekt');
  return paket;
}

/** Notfallzettel: 20 Byte Zufall, Crockford-Base32 ohne U, wortgleich zu apps/tagebuch/src/lib/krypto.ts. */
const WIEDERHERSTELLUNG_BYTES = 20;
const ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';

/** Einen neuen Notfallzettel in Vierergruppen erzeugen. */
export function notfallzettelErzeugen(): string {
  fordereKontext();
  const bytes = crypto.getRandomValues(new Uint8Array(WIEDERHERSTELLUNG_BYTES));
  let bits = 0;
  let wert = 0;
  let zeichen = '';
  for (const b of bytes) {
    wert = (wert << 8) | b;
    bits += 8;
    while (bits >= 5) {
      zeichen += ALPHABET[(wert >>> (bits - 5)) & 31];
      bits -= 5;
    }
  }
  if (bits > 0) zeichen += ALPHABET[(wert << (5 - bits)) & 31];
  return (zeichen.match(/.{1,4}/g) ?? []).join('-');
}

/** Was `PUT /tresor/wurzel` erwartet: beide Zweige. */
export type WurzelPakete = Required<TagebuchPakete>;

async function zweigVerpacken(dek: CryptoKey, geheimnis: string, iterationen: number) {
  const salz = inBase64(crypto.getRandomValues(new Uint8Array(16)));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const k = await kek(geheimnis, salz, iterationen, ['wrapKey']);
  const wrap = await crypto.subtle.wrapKey('raw', dek, k, { name: 'AES-GCM', iv: buf(iv) });
  return { salz, wrap: inBase64(wrap), iv: inBase64(iv) };
}

/**
 * Die Tresor-Wurzel eines neuen Kontos erzeugen: Datenschlüssel, zweimal verpackt.
 *
 * Früher gab es das nur im Tagebuch, das stillgelegt wird. Der Datenschlüssel
 * verlässt diesen Aufruf nicht; zurück kommen nur die Pakete und der
 * Notfallzettel, der danach nirgends mehr steht.
 *
 * Vor der Rückgabe werden beide Zweige wieder geöffnet und gegen den
 * Datenschlüssel geprüft. Ein Paket, das sich nicht öffnen lässt, sähe beim
 * Anlegen gut aus und sperrte später alles aus, was darunter hängt.
 */
export async function wurzelErzeugen(
  passphrase: string,
): Promise<{ pakete: WurzelPakete; notfallzettel: string }> {
  fordereKontext();
  if (passphrase.length < MINDESTLAENGE_PASSPHRASE) {
    throw new SichtFehler(`Die Passphrase braucht mindestens ${MINDESTLAENGE_PASSPHRASE} Zeichen.`, 'defekt');
  }
  const dek = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, true, ['encrypt', 'decrypt']);
  const notfallzettel = notfallzettelErzeugen();
  const [pass, wied] = await Promise.all([
    zweigVerpacken(dek, passphrase, KDF_ITERATIONEN_MIN),
    zweigVerpacken(dek, schluesselNormalisieren(notfallzettel), KDF_ITERATIONEN_MIN),
  ]);
  const pakete: WurzelPakete = {
    kdf: KDF_NAME,
    kdf_iterationen: KDF_ITERATIONEN_MIN,
    salz_passphrase: pass.salz,
    wrap_passphrase: pass.wrap,
    wrap_passphrase_iv: pass.iv,
    salz_wiederherstellung: wied.salz,
    wrap_wiederherstellung: wied.wrap,
    wrap_wiederherstellung_iv: wied.iv,
  };
  const [roh, mitPass, mitZettel] = await Promise.all([
    crypto.subtle.exportKey('raw', dek),
    tagebuchOeffnen(pakete, passphrase, false, true).then((k) => crypto.subtle.exportKey('raw', k)),
    tagebuchOeffnen(pakete, notfallzettel, true, true).then((k) => crypto.subtle.exportKey('raw', k)),
  ]);
  const soll = inBase64(roh);
  if (inBase64(mitPass) !== soll || inBase64(mitZettel) !== soll) {
    throw new SichtFehler('Die neuen Pakete öffnen nicht denselben Schlüssel.', 'defekt');
  }
  return { pakete, notfallzettel };
}

async function aesOeffnen(schluessel: CryptoKey, iv: Uint8Array, c: Uint8Array): Promise<ArrayBuffer> {
  try {
    return await crypto.subtle.decrypt({ name: 'AES-GCM', iv: buf(iv) }, schluessel, buf(c));
  } catch {
    throw new SichtFehler('Lässt sich mit diesem Schlüssel nicht öffnen.', 'falscher-schluessel');
  }
}

/** NK und den privaten Einwurf-Schlüssel aus den Paketen des Dienstes holen. */
export async function notizSchluesselOeffnen(dek: CryptoKey, p: NotizPakete): Promise<Schluessel> {
  const nkRoh = await aesOeffnen(dek, ausBase64(p.nk_iv), ausBase64(p.nk_wrap));
  const nk = await crypto.subtle.importKey('raw', nkRoh, 'AES-GCM', false, ['encrypt', 'decrypt']);
  new Uint8Array(nkRoh).fill(0);
  const pkcs8 = await aesOeffnen(nk, ausBase64(p.einwurf_priv_iv), ausBase64(p.einwurf_priv));
  const einwurf = await crypto.subtle.importKey('pkcs8', pkcs8, { name: 'ECDH', namedCurve: 'P-256' }, false, [
    'deriveBits',
  ]);
  new Uint8Array(pkcs8).fill(0);
  return { nk, einwurf };
}

export async function notizTresorAnlegen(dek: CryptoKey): Promise<{ pakete: NotizPakete; schluessel: Schluessel }> {
  fordereKontext();
  const nkRoh = crypto.getRandomValues(new Uint8Array(32));
  const nkIv = crypto.getRandomValues(new Uint8Array(12));
  const nkWrap = await crypto.subtle.encrypt({ name: 'AES-GCM', iv: buf(nkIv) }, dek, buf(nkRoh));
  const nkWeg = await crypto.subtle.importKey('raw', buf(nkRoh), 'AES-GCM', false, ['encrypt']);
  const paar = await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
  const pkcs8 = await crypto.subtle.exportKey('pkcs8', paar.privateKey);
  const spki = await crypto.subtle.exportKey('spki', paar.publicKey);
  const privIv = crypto.getRandomValues(new Uint8Array(12));
  const privWrap = await crypto.subtle.encrypt({ name: 'AES-GCM', iv: buf(privIv) }, nkWeg, pkcs8);
  const pakete: NotizPakete = {
    nk_wrap: inBase64(nkWrap),
    nk_iv: inBase64(nkIv),
    einwurf_pub: inBase64(spki),
    einwurf_priv: inBase64(privWrap),
    einwurf_priv_iv: inBase64(privIv),
  };
  nkRoh.fill(0);
  new Uint8Array(pkcs8).fill(0);
  return { pakete, schluessel: await notizSchluesselOeffnen(dek, pakete) };
}

// --- Chiffrat einer Notiz ---------------------------------------------------

export interface NotizKlartext {
  titel: string;
  inhalt: string;
  tags: string[];
}

interface ChiffreForm {
  v: number;
  art: 'nk' | 'einwurf';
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

/** Ein Chiffrat (`nk` oder `einwurf`) öffnen; liefert das JSON darin. */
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
    form.art === 'einwurf' && form.epk ? await einwurfSchluessel(s.einwurf, ausBase64(form.epk)) : s.nk;
  const klar = await aesOeffnen(schluessel, ausBase64(form.iv), ausBase64(form.c));
  return JSON.parse(new TextDecoder().decode(klar)) as T;
}

/** Eine Notiz öffnen. Fehlende Felder werden leer, statt die Notiz für kaputt zu erklären. */
export async function notizOeffnen(chiffre: string, s: Schluessel): Promise<NotizKlartext> {
  const d = await chiffreOeffnen<Partial<NotizKlartext>>(chiffre, s);
  return {
    titel: typeof d.titel === 'string' ? d.titel : '',
    inhalt: typeof d.inhalt === 'string' ? d.inhalt : '',
    tags: Array.isArray(d.tags) ? d.tags.filter((t): t is string => typeof t === 'string') : [],
  };
}

/** Beliebiges JSON mit NK verschlüsseln (`art: nk`). */
export async function chiffreSchreiben(klar: unknown, s: Schluessel): Promise<string> {
  fordereKontext();
  // Jedes Chiffrat bekommt einen eigenen IV; bei GCM wäre ein zweites Mal
  // derselbe der Verlust der Vertraulichkeit.
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const c = await crypto.subtle.encrypt(
    { name: 'AES-GCM', iv: buf(iv) },
    s.nk,
    buf(new TextEncoder().encode(JSON.stringify(klar))),
  );
  return JSON.stringify({ v: 1, art: 'nk', iv: inBase64(iv), c: inBase64(c) });
}

export function notizVerschluesseln(klar: NotizKlartext, s: Schluessel): Promise<string> {
  return chiffreSchreiben({ titel: klar.titel, inhalt: klar.inhalt, tags: klar.tags }, s);
}

// --- Anhänge ----------------------------------------------------------------

export interface AnhangMeta {
  dateiname: string;
  mime: string;
}

/** Datei verschlüsseln: IV (12 Byte) gefolgt vom Chiffrat. */
export async function dateiVerschluesseln(daten: ArrayBuffer, s: Schluessel): Promise<Uint8Array> {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const c = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv: buf(iv) }, s.nk, daten));
  const aus = new Uint8Array(12 + c.length);
  aus.set(iv);
  aus.set(c, 12);
  return aus;
}

export async function dateiEntschluesseln(daten: ArrayBuffer, s: Schluessel): Promise<ArrayBuffer> {
  const alles = new Uint8Array(daten);
  if (alles.length < 28) throw new SichtFehler('Datei ist zu kurz.', 'defekt');
  return aesOeffnen(s.nk, alles.subarray(0, 12), alles.subarray(12));
}
