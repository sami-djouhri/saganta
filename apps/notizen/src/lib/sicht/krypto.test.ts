import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import {
  SichtFehler,
  ausBase64,
  chiffreOeffnen,
  dateiEntschluesseln,
  dateiVerschluesseln,
  notizOeffnen,
  notizSchluesselOeffnen,
  notizTresorAnlegen,
  notizVerschluesseln,
  notfallzettelErzeugen,
  passphraseNeuVerpacken,
  schluesselNormalisieren,
  tagebuchOeffnen,
  wurzelErzeugen,
  type NotizPakete,
  type TagebuchPakete,
} from './krypto';

// Dieselben Werte prüfen Dienst und App; erzeugt mit einer zweiten, schlichten
// WebCrypto-Fassung (docs/notizen-sichtmodell/vektoren-erzeugen.mjs).
const v = JSON.parse(
  readFileSync(fileURLToPath(new URL('../../../../../docs/notizen-sichtmodell/vektoren.json', import.meta.url)), 'utf8'),
) as {
  tagebuch: { passphrase: string; pakete: TagebuchPakete };
  notizen: NotizPakete;
  klartext: { titel: string; inhalt: string; tags: string[] };
  chiffre_nk: string;
  chiffre_einwurf: string;
  datei_klar: string;
  datei_chiffrat: string;
  meta_klar: unknown;
  meta_chiffre: string;
};

async function geoeffnet() {
  const dek = await tagebuchOeffnen(v.tagebuch.pakete, v.tagebuch.passphrase);
  return notizSchluesselOeffnen(dek, v.notizen);
}

describe('Prüfvektoren', () => {
  it('öffnet die Kette von der Passphrase bis zur Notiz, beide Arten', async () => {
    const s = await geoeffnet();
    expect(await notizOeffnen(v.chiffre_nk, s)).toEqual(v.klartext);
    expect(await notizOeffnen(v.chiffre_einwurf, s)).toEqual(v.klartext);
    expect(await chiffreOeffnen(v.meta_chiffre, s)).toEqual(v.meta_klar);
  });

  it('öffnet die Datei', async () => {
    const s = await geoeffnet();
    const klar = await dateiEntschluesseln(ausBase64(v.datei_chiffrat).buffer as ArrayBuffer, s);
    expect(new Uint8Array(klar)).toEqual(ausBase64(v.datei_klar));
  });

  it('meldet eine falsche Passphrase als solche', async () => {
    await expect(tagebuchOeffnen(v.tagebuch.pakete, 'falsch')).rejects.toMatchObject({ art: 'falscher-schluessel' });
  });

  it('ohne Notfallzettel-Zweig eine klare Meldung statt eines Absturzes', async () => {
    await expect(tagebuchOeffnen(v.tagebuch.pakete, 'X', true)).rejects.toBeInstanceOf(SichtFehler);
  });
});

describe('Rundlauf', () => {
  it('ein neuer Tresor öffnet, was er schreibt, auch über die Pakete', async () => {
    const dek = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
    const { pakete, schluessel } = await notizTresorAnlegen(dek);
    const klar = { titel: 'Ä', inhalt: 'x'.repeat(5000), tags: ['a'] };
    const chiffre = await notizVerschluesseln(klar, schluessel);
    expect(JSON.parse(chiffre)).toMatchObject({ v: 1, art: 'nk' });
    expect(await notizOeffnen(chiffre, await notizSchluesselOeffnen(dek, pakete))).toEqual(klar);
    const datei = new TextEncoder().encode('Hallo');
    const zu = await dateiVerschluesseln(datei.buffer as ArrayBuffer, schluessel);
    expect(new TextDecoder().decode(await dateiEntschluesseln(zu.buffer as ArrayBuffer, schluessel))).toBe('Hallo');
  });

  it('der Notfallzettel verzeiht O/0 und I/1', () => {
    expect(schluesselNormalisieren('abcd-oil1 ')).toBe('ABCD0111');
  });
});

// PBKDF mit >= 310 000 Runden braucht auf dem Pi-Runner mehr als die 5 s von vitest.
const LANGSAM = { timeout: 30_000 };

describe('Passphrase wechseln', LANGSAM, () => {
  const neu = 'eine ganz neue Passphrase';

  it('das neue Paket öffnet dieselbe Kette, die alte Passphrase nicht mehr', async () => {
    const paket = await passphraseNeuVerpacken(v.tagebuch.pakete, v.tagebuch.passphrase, false, neu);
    expect(Object.keys(paket).sort()).toEqual(
      ['kdf', 'kdf_iterationen', 'salz_passphrase', 'wrap_passphrase', 'wrap_passphrase_iv'].sort(),
    );
    expect(paket.kdf_iterationen).toBeGreaterThanOrEqual(310_000);
    const pakete = { ...v.tagebuch.pakete, ...paket };
    const dek = await tagebuchOeffnen(pakete, neu);
    const s = await notizSchluesselOeffnen(dek, v.notizen);
    expect(await notizOeffnen(v.chiffre_nk, s)).toEqual(v.klartext);
    await expect(tagebuchOeffnen(pakete, v.tagebuch.passphrase)).rejects.toBeInstanceOf(SichtFehler);
  });

  it('falsche alte Passphrase und zu kurze neue werden abgelehnt', async () => {
    await expect(passphraseNeuVerpacken(v.tagebuch.pakete, 'falsch', false, neu)).rejects.toBeInstanceOf(SichtFehler);
    await expect(passphraseNeuVerpacken(v.tagebuch.pakete, v.tagebuch.passphrase, false, 'kurz')).rejects.toThrow(
      /mindestens 12/,
    );
  });
});

describe('Wurzel anlegen', LANGSAM, () => {
  it('beide Zweige öffnen denselben Schlüssel, und darunter entsteht ein Notiz-Tresor', async () => {
    const { pakete, notfallzettel } = await wurzelErzeugen('eine lange Probe-Passphrase');
    expect(pakete.kdf_iterationen).toBeGreaterThanOrEqual(310_000);
    expect(notfallzettel).toMatch(/^([0-9A-HJKMNP-TV-Z]{4}-){7}[0-9A-HJKMNP-TV-Z]{4}$/);
    const mitPass = await tagebuchOeffnen(pakete, 'eine lange Probe-Passphrase');
    const neu = await notizTresorAnlegen(mitPass);
    const mitZettel = await tagebuchOeffnen(pakete, notfallzettel.toLowerCase().replace(/0/g, 'o'), true);
    const s = await notizSchluesselOeffnen(mitZettel, neu.pakete);
    const klar = { titel: 'Probe', inhalt: 'nur erfunden', tags: [] };
    expect(await notizOeffnen(await notizVerschluesseln(klar, neu.schluessel), s)).toEqual(klar);
  });

  it('eine falsche Passphrase öffnet die neue Wurzel nicht, eine kurze wird abgelehnt', async () => {
    const { pakete } = await wurzelErzeugen('eine lange Probe-Passphrase');
    await expect(tagebuchOeffnen(pakete, 'eine andere Passphrase')).rejects.toBeInstanceOf(SichtFehler);
    await expect(wurzelErzeugen('kurz')).rejects.toBeInstanceOf(SichtFehler);
  });

  it('jeder Notfallzettel ist neu', () => {
    expect(notfallzettelErzeugen()).not.toBe(notfallzettelErzeugen());
  });
});
