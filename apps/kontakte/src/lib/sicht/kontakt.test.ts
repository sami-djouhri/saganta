import { describe, expect, it } from 'vitest';
import type { Kontakt } from '#lib/typen.ts';
import { anstehendAus, ansicht, gruppenAus, klartextZumSpeichern, sortiert, spiegelAus } from './kontakt';
import { klartextAus } from './krypto';

function kontakt(teil: Partial<Kontakt> = {}): Kontakt {
  return {
    id: 'k1', name: '', telefon: null, email: null, adresse: null, geburtstag: null, jahrestage: [],
    gruppe: null, termine: [], notiz: null, herkunft: null, lat: null, lon: null, ort_stand: null,
    ort_genauigkeit: null, chiffre: '{"v":1}', spiegel: [], privat: true, geloescht_am: null,
    telefone: [], emails: [], adressen: [], links: [], beziehungen: [], felder_stand: 1, bild_stand: null,
    erstellt_am: '2026-11-01T00:00:00', geaendert_am: '2026-11-01T00:00:00', ...teil,
  };
}

describe('ansicht', () => {
  it('offene Kontakte bleiben, wie sie sind', () => {
    const k = kontakt({ privat: false, chiffre: null, name: 'Anna' });
    expect(ansicht(k, null)).toMatchObject({ name: 'Anna', gesperrt: false });
  });
  it('ohne Schlüssel gesperrt, mit Schlüssel der Klartext', () => {
    expect(ansicht(kontakt(), null).gesperrt).toBe(true);
    const s = ansicht(kontakt({ termine: [{ ref: 't', label: 'T', start: null }] }), klartextAus({ name: 'Ben', adresse: 'Weg 1', lat: 1, lon: 2, ort_genauigkeit: 'strasse' }));
    expect(s).toMatchObject({ name: 'Ben', gesperrt: false, ort_stand: 'gefunden', lat: 1 });
    expect(s.termine).toHaveLength(1);
  });
});

describe('spiegelAus', () => {
  it('nur Monat und Tag', () => {
    expect(spiegelAus({ geburtstag: '1992-02-29', jahrestage: [{ bezeichnung: 'H', datum: '2020-06-20' }, { bezeichnung: 'x', datum: 'kaputt' }] }))
      .toEqual([{ art: 'geburtstag', md: '02-29' }, { art: 'jahrestag', md: '06-20' }]);
  });
});

describe('anstehendAus', () => {
  const k = ansicht(kontakt(), klartextAus({ name: 'Clara', geburtstag: '1992-02-29', jahrestage: [{ bezeichnung: 'Hochzeitstag', datum: '2020-12-01' }] }));
  it('Schaltjahrsgeburtstag fällt auf den 28.', () => {
    const a = anstehendAus([k], '2027-02-20');
    expect(a[0]).toMatchObject({ name: 'Clara', datum: '2027-02-28', in_tagen: 8, zahl: 35, art: 'geburtstag' });
  });
  it('über den Jahreswechsel und mit Grenze', () => {
    expect(anstehendAus([k], '2026-11-22').map((a) => [a.bezeichnung, a.in_tagen, a.zahl])).toEqual([['Hochzeitstag', 9, 6]]);
    expect(anstehendAus([k], '2026-11-22', 9)).toEqual([]);
  });
  it('gesperrte zählen nicht, Ereignis in der Zukunft auch nicht', () => {
    expect(anstehendAus([ansicht(kontakt(), null)], '2026-11-22')).toEqual([]);
    const neu = ansicht(kontakt(), klartextAus({ name: 'D', geburtstag: '2030-11-25' }));
    expect(anstehendAus([neu], '2026-11-22')).toEqual([]);
  });
});

describe('Gruppen und Reihenfolge', () => {
  const a = ansicht(kontakt({ id: 'a' }), klartextAus({ name: 'berta', gruppe: 'Familie' }));
  const b = ansicht(kontakt({ id: 'b' }), klartextAus({ name: 'Anton', gruppe: 'arbeit' }));
  const c = ansicht(kontakt({ id: 'c' }), null);
  it('Gruppen ohne Doppel, gesperrte zuletzt', () => {
    expect(gruppenAus([a, b, c, a])).toEqual(['arbeit', 'Familie']);
    expect(sortiert([c, a, b]).map((k) => k.id)).toEqual(['b', 'a', 'c']);
  });
});

describe('klartextZumSpeichern', () => {
  const felder = { name: 'E', telefon: null, email: null, adresse: 'Weg 1', gruppe: null, notiz: null, geburtstag: null, jahrestage: [],
    telefone: [], emails: [], adressen: [{ art: 'wohnung' as const, wert: 'Weg 1' }], links: [], beziehungen: [] };
  it('gleiche Adresse behält den Punkt', () => {
    expect(klartextZumSpeichern(felder, { adresse: 'Weg 1', lat: 1, lon: 2, ort_genauigkeit: 'hand' }))
      .toEqual({ klar: { ...felder, lat: 1, lon: 2, ort_genauigkeit: 'hand' }, ortSuchen: false });
  });
  it('neue Adresse sucht neu, leere löscht', () => {
    expect(klartextZumSpeichern(felder, { adresse: 'Weg 2', lat: 1, lon: 2, ort_genauigkeit: 'adresse' }).ortSuchen).toBe(true);
    expect(klartextZumSpeichern({ ...felder, adresse: null }, { adresse: 'Weg 2', lat: 1, lon: 2, ort_genauigkeit: 'adresse' }))
      .toEqual({ klar: { ...felder, adresse: null, lat: null, lon: null, ort_genauigkeit: null }, ortSuchen: false });
  });
});
