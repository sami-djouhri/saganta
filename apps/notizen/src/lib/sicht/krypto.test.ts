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
  schluesselNormalisieren,
  tagebuchOeffnen,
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
