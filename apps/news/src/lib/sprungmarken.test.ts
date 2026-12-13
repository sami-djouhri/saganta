/**
 * Dieselben Faelle wie die App (feature-nachrichten `LeselisteTest`,
 * „sprungmarken aus den laengen, ohne ton zaehlt nicht“); wer hier aendert,
 * aendert dort mit.
 */
import { describe, expect, it } from 'vitest';
import { markeBei, markenAus, zeit } from './sprungmarken';

const abschnitte = [
  { nr: 1, art: 'begruessung', dauer_s: 4.0 },
  { nr: 2, art: 'tag', dauer_s: null },
  { nr: 3, art: 'meldung', dauer_s: 10.5 },
  { nr: 4, art: 'schluss', dauer_s: 3.0 },
];

describe('Sprungmarken', () => {
  it('aus den Laengen, ohne Ton zaehlt nicht', () => {
    const m = markenAus(abschnitte);
    expect(m).toEqual([
      { nr: 1, startMs: 0, endeMs: 4000 },
      { nr: 3, startMs: 4000, endeMs: 14500 },
      { nr: 4, startMs: 14500, endeMs: 17500 },
    ]);
    expect(markeBei(m, 5000)?.nr).toBe(3);
    expect(markeBei(m, 20_000)).toBeNull();
    // Die echte Datei ist kuerzer: nichts zeigt darueber hinaus.
    expect(markenAus(abschnitte, 12_000)).toEqual([
      { nr: 1, startMs: 0, endeMs: 4000 },
      { nr: 3, startMs: 4000, endeMs: 12000 },
    ]);
  });

  it('ordnet nach Nummer, nicht nach Lieferreihenfolge', () => {
    expect(markenAus([...abschnitte].reverse()).map((m) => m.nr)).toEqual([1, 3, 4]);
  });

  it('schreibt die Zeit wie die App (Klartext.dauer)', () => {
    expect(zeit(65_000)).toBe('1:05');
  });
});
