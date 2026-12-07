import { describe, expect, it } from 'vitest';
import { fokusAus, gesamtMs, minutenFuerDauer, pausiert, uhrText, weiter, type Fokus } from './fokus';

const f: Fokus = { aufgabeId: 't1', titel: 'Bad putzen', laeuftSeitMs: 1_000, bisherMs: 60_000 };

describe('fokus', () => {
  it('misst an der wanduhr, pause friert ein, weiter setzt neu an', () => {
    expect(gesamtMs(f, 61_000)).toBe(120_000);
    const p = pausiert(f, 61_000);
    expect(p.laeuftSeitMs).toBeNull();
    expect(gesamtMs(p, 999_999)).toBe(120_000);
    expect(pausiert(p, 5)).toBe(p);
    const w = weiter(p, 200_000);
    expect(gesamtMs(w, 230_000)).toBe(150_000);
    expect(weiter(w, 1)).toBe(w);
    // Uhr laeuft rueckwaerts (Zeitumstellung, Geraetewechsel): nie negativ.
    expect(gesamtMs(f, 0)).toBe(60_000);
  });

  it('minuten fuer die dauer', () => {
    expect(minutenFuerDauer(10_000)).toBe(1);
    expect(minutenFuerDauer(90_000)).toBe(2);
    expect(minutenFuerDauer(25 * 3_600_000)).toBe(1440);
  });

  it('uhrtext', () => {
    expect(uhrText(307_000)).toBe('5:07');
    expect(uhrText(3_907_000)).toBe('1:05:07');
    expect(uhrText(-5)).toBe('0:00');
  });

  it('liest nur einen gueltigen gespeicherten fokus', () => {
    expect(fokusAus(JSON.stringify(f))).toEqual(f);
    expect(fokusAus(null)).toBeNull();
    expect(fokusAus('kaputt')).toBeNull();
    expect(fokusAus(JSON.stringify({ titel: 'x', bisherMs: 1 }))).toBeNull();
  });
});
