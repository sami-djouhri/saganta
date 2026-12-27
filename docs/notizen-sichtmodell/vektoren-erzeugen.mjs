// Prüfvektoren für das Sichtmodell der Notizen erzeugen (einmalig, Ergebnis liegt
// daneben als vektoren.json). Bewusst eine eigene, schlichte WebCrypto-Fassung
// und nicht das Modul der Web-App: so prüft jeder Client gegen eine zweite
// Umsetzung und nicht gegen sich selbst.
//
//   node docs/notizen-sichtmodell/vektoren-erzeugen.mjs > docs/notizen-sichtmodell/vektoren.json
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

const nkRoh = zufall(32);
const nkIv = zufall(12);
const nkWrap = await subtle.encrypt({ name: 'AES-GCM', iv: nkIv }, dek, nkRoh);
const nk = await subtle.importKey('raw', nkRoh, 'AES-GCM', false, ['encrypt', 'decrypt']);

const paar = await subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
const pkcs8 = await subtle.exportKey('pkcs8', paar.privateKey);
const spki = await subtle.exportKey('spki', paar.publicKey);
const privIv = zufall(12);
const einwurfPriv = await subtle.encrypt({ name: 'AES-GCM', iv: privIv }, nk, pkcs8);

const klartext = {
  titel: 'Prüfnotiz ÄÖÜ ß',
  inhalt: 'Zeile 1\n[[Andere Notiz]] und `code`\n- [ ] offen',
  tags: ['haus', 'test'],
};
const notizIv = zufall(12);
const notizC = await subtle.encrypt({ name: 'AES-GCM', iv: notizIv }, nk, text(JSON.stringify(klartext)));
const chiffreNk = JSON.stringify({ v: 1, art: 'nk', iv: b64(notizIv), c: b64(notizC) });

const wegwerf = await subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
const epk = new Uint8Array(await subtle.exportKey('raw', wegwerf.publicKey));
const geheimnis = await subtle.deriveBits({ name: 'ECDH', public: paar.publicKey }, wegwerf.privateKey, 256);
const hkdf = await subtle.importKey('raw', geheimnis, 'HKDF', false, ['deriveKey']);
const einwurfSchluessel = await subtle.deriveKey(
  { name: 'HKDF', hash: 'SHA-256', salt: epk, info: text('saganta-notizen-einwurf-v1') },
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

const dateiKlar = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, ...text('Pruefbild')]);
const dateiIv = zufall(12);
const dateiC = new Uint8Array(await subtle.encrypt({ name: 'AES-GCM', iv: dateiIv }, nk, dateiKlar));
const meta = { dateiname: 'bild.png', mime: 'image/png' };
const metaIv = zufall(12);
const metaC = await subtle.encrypt({ name: 'AES-GCM', iv: metaIv }, nk, text(JSON.stringify(meta)));

console.log(
  JSON.stringify(
    {
      _hinweis:
        'Pruefvektoren fuer das Sichtmodell der Notizen (README.md daneben). Web, App und Dienst muessen sie oeffnen koennen. Zufall bzw. erfunden.',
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
      notizen: {
        nk_wrap: b64(nkWrap),
        nk_iv: b64(nkIv),
        einwurf_pub: b64(spki),
        einwurf_priv: b64(einwurfPriv),
        einwurf_priv_iv: b64(privIv),
      },
      nk: b64(nkRoh),
      einwurf_pkcs8: b64(pkcs8),
      klartext,
      chiffre_nk: chiffreNk,
      chiffre_einwurf: chiffreEinwurf,
      datei_klar: b64(dateiKlar),
      datei_chiffrat: b64(new Uint8Array([...dateiIv, ...dateiC])),
      meta_klar: meta,
      meta_chiffre: JSON.stringify({ v: 1, art: 'nk', iv: b64(metaIv), c: b64(metaC) }),
    },
    null,
    1,
  ),
);
