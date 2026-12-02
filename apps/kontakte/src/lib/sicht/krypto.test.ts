import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import {
  SichtFehler,
  kontaktOeffnen,
  kontaktSchluesselOeffnen,
  kontaktTresorAnlegen,
  kontaktVerschluesseln,
  klartextAus,
  tagebuchOeffnen,
  type KontaktKlartext,
  type KontaktPakete,
  type TagebuchPakete,
} from './krypto';

// Dieselben Werte prüfen Dienst und App; erzeugt mit einer zweiten, schlichten
// WebCrypto-Fassung (docs/kontakte-sichtmodell/vektoren-erzeugen.mjs).
const v = JSON.parse(
  readFileSync(fileURLToPath(new URL('../../../../../docs/kontakte-sichtmodell/vektoren.json', import.meta.url)), 'utf8'),
) as {
  tagebuch: { passphrase: string; pakete: TagebuchPakete };
  kontakte: KontaktPakete;
  klartext: KontaktKlartext;
  chiffre_kk: string;
  chiffre_einwurf: string;
};

async function geoeffnet() {
  const dek = await tagebuchOeffnen(v.tagebuch.pakete, v.tagebuch.passphrase);
  return kontaktSchluesselOeffnen(dek, v.kontakte);
}

describe('Prüfvektoren', () => {
  it('öffnet die Kette von der Passphrase bis zum Kontakt, beide Arten', async () => {
    const s = await geoeffnet();
    expect(await kontaktOeffnen(v.chiffre_kk, s)).toEqual(v.klartext);
    expect(await kontaktOeffnen(v.chiffre_einwurf, s)).toEqual(v.klartext);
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
    const { pakete, schluessel } = await kontaktTresorAnlegen(dek);
    const klar = klartextAus({ name: 'Ärger Öß', telefon: '0123', jahrestage: [{ bezeichnung: 'x', datum: '2020-01-01' }] });
    const chiffre = await kontaktVerschluesseln(klar, schluessel);
    expect(JSON.parse(chiffre)).toMatchObject({ v: 1, art: 'kk' });
    expect(await kontaktOeffnen(chiffre, await kontaktSchluesselOeffnen(dek, pakete))).toEqual(klar);
  });

  it('ein Kontakt mit fehlenden oder kaputten Feldern bleibt lesbar', () => {
    expect(klartextAus({ name: 5, lat: 'x', jahrestage: [{ bezeichnung: 1 }] })).toEqual({
      name: '', telefon: null, email: null, adresse: null, gruppe: null, notiz: null,
      geburtstag: null, jahrestage: [], lat: null, lon: null, ort_genauigkeit: null,
    });
  });
});
