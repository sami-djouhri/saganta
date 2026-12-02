// Prüfvektoren für das Sichtmodell der Kontakte erzeugen (einmalig, Ergebnis liegt
// daneben als vektoren.json). Bewusst eine eigene, schlichte WebCrypto-Fassung
// und nicht das Modul der Web-App: so prüft jeder Client gegen eine zweite
// Umsetzung und nicht gegen sich selbst.
//
//   node docs/kontakte-sichtmodell/vektoren-erzeugen.mjs > docs/kontakte-sichtmodell/vektoren.json
//
// Alle Werte sind Zufall bzw. erfunden.
const { subtle } = globalThis.crypto;
const zufall = (n) => crypto.getRandomValues(new Uint8Array(n));
const b64 = (x) => Buffer.from(x instanceof ArrayBuffer ? new Uint8Array(x) : x).toString('base64');
const text = (s) => new TextEncoder().encode(s);

const passphrase = 'korrekt pferd batterie heftklammer';
const salz = zufall(16);
const iterationen = 1000;
const roh = await subtle.importKey('raw', text(passphrase), 'PBKDF2', false, ['deriveKey']);
const kek = await subtle.deriveKey(
  { name: 'PBKDF2', salt: salz, iterations: iterationen, hash: 'SHA-256' },
  roh,
  { name: 'AES-GCM', length: 256 },
  false,
  ['wrapKey', 'unwrapKey'],
);
const dek = await subtle.generateKey({ name: 'AES-GCM', length: 256 }, true, ['encrypt', 'decrypt']);
const wrapIv = zufall(12);
const wrap = await subtle.wrapKey('raw', dek, kek, { name: 'AES-GCM', iv: wrapIv });

const kkRoh = zufall(32);
const kkIv = zufall(12);
const kkWrap = await subtle.encrypt({ name: 'AES-GCM', iv: kkIv }, dek, kkRoh);
const kk = await subtle.importKey('raw', kkRoh, 'AES-GCM', false, ['encrypt', 'decrypt']);

const paar = await subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
const pkcs8 = await subtle.exportKey('pkcs8', paar.privateKey);
const spki = await subtle.exportKey('spki', paar.publicKey);
const privIv = zufall(12);
const einwurfPriv = await subtle.encrypt({ name: 'AES-GCM', iv: privIv }, kk, pkcs8);

const klartext = {
  name: 'Prüfperson Ärger-Öß',
  telefon: '+49 30 1234567',
  email: 'pruef@example.invalid',
  adresse: 'Musterweg 1, 12345 Erfundenstadt',
  gruppe: 'Familie',
  notiz: 'Zeile 1\nZeile 2',
  geburtstag: '1992-02-29',
  jahrestage: [{ bezeichnung: 'Hochzeitstag', datum: '2020-06-20' }],
  lat: 52.5,
  lon: 13.4,
  ort_genauigkeit: 'strasse',
};
const kontaktIv = zufall(12);
const kontaktC = await subtle.encrypt({ name: 'AES-GCM', iv: kontaktIv }, kk, text(JSON.stringify(klartext)));
const chiffreKk = JSON.stringify({ v: 1, art: 'kk', iv: b64(kontaktIv), c: b64(kontaktC) });

const wegwerf = await subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
const epk = new Uint8Array(await subtle.exportKey('raw', wegwerf.publicKey));
const geheimnis = await subtle.deriveBits({ name: 'ECDH', public: paar.publicKey }, wegwerf.privateKey, 256);
const hkdf = await subtle.importKey('raw', geheimnis, 'HKDF', false, ['deriveKey']);
const einwurfSchluessel = await subtle.deriveKey(
  { name: 'HKDF', hash: 'SHA-256', salt: epk, info: text('saganta-kontakte-einwurf-v1') },
  hkdf,
  { name: 'AES-GCM', length: 256 },
  false,
  ['encrypt'],
);
const einwurfIv = zufall(12);
const einwurfC = await subtle.encrypt(
  { name: 'AES-GCM', iv: einwurfIv },
  einwurfSchluessel,
  text(JSON.stringify(klartext)),
);
const chiffreEinwurf = JSON.stringify({ v: 1, art: 'einwurf', epk: b64(epk), iv: b64(einwurfIv), c: b64(einwurfC) });

console.log(
  JSON.stringify(
    {
      _hinweis:
        'Pruefvektoren fuer das Sichtmodell der Kontakte (README.md daneben). Web, App und Dienst muessen sie oeffnen koennen. Zufall bzw. erfunden.',
      tagebuch: {
        passphrase,
        pakete: {
          kdf: 'PBKDF2-SHA256',
          kdf_iterationen: iterationen,
          salz_passphrase: b64(salz),
          wrap_passphrase: b64(wrap),
          wrap_passphrase_iv: b64(wrapIv),
        },
        dek: b64(await subtle.exportKey('raw', dek)),
      },
      kontakte: {
        kk_wrap: b64(kkWrap),
        kk_iv: b64(kkIv),
        einwurf_pub: b64(spki),
        einwurf_priv: b64(einwurfPriv),
        einwurf_priv_iv: b64(privIv),
      },
      kk: b64(kkRoh),
      einwurf_pkcs8: b64(pkcs8),
      klartext,
      chiffre_kk: chiffreKk,
      chiffre_einwurf: chiffreEinwurf,
    },
    null,
    1,
  ),
);
