import { describe, expect, it } from 'vitest';
import { kontakteAmTermin, kontakteKurz, type VerweiseNachRef } from './kontaktverweise';

const anna = { id: 'k1', privat: false, name: 'Anna' };
const ben = { id: 'k2', privat: false, name: 'Ben' };
const geheim = { id: 'k3', privat: true, name: '' };

describe('kontakteAmTermin', () => {
  it('findet einen Einzeltermin auch nach dem Verschieben (Datum in der Kennung alt)', () => {
    const v: VerweiseNachRef = { 'abc::2026-12-07': [anna] };
    expect(kontakteAmTermin({ id: 'abc', vorkommen_id: 'abc::2026-12-09' }, v)).toEqual([anna]);
    expect(kontakteAmTermin({ id: 'abc' }, v)).toEqual([anna]);
  });

  it('trifft keinen anderen Termin mit gleichem Anfang der Kennung', () => {
    const v: VerweiseNachRef = { 'abcd::2026-12-07': [anna] };
    expect(kontakteAmTermin({ id: 'abc' }, v)).toEqual([]);
  });

  it('bindet bei Serien an das genaue Vorkommen', () => {
    const v: VerweiseNachRef = { 'r1::2026-12-08': [ben] };
    const serie = { recurrence_rule: 'FREQ=WEEKLY', series_id: 'r1' };
    expect(kontakteAmTermin({ ...serie, id: 'r1::2026-12-08' }, v)).toEqual([ben]);
    expect(kontakteAmTermin({ ...serie, id: 'r1::2026-12-15' }, v)).toEqual([]);
  });

  it('nimmt einen Verweis auf die ganze Reihe an jedem Vorkommen und doppelt nicht', () => {
    const v: VerweiseNachRef = { r1: [ben], 'r1::2026-12-08': [ben, geheim] };
    const serie = { recurrence_rule: 'FREQ=WEEKLY', series_id: 'r1' };
    expect(kontakteAmTermin({ ...serie, id: 'r1::2026-12-08' }, v)).toEqual([ben, geheim]);
    expect(kontakteAmTermin({ ...serie, id: 'r1::2026-12-15' }, v)).toEqual([ben]);
  });

  it('gibt ohne Verknüpfung eine leere Liste', () => {
    expect(kontakteAmTermin({ id: 'x' }, {})).toEqual([]);
    expect(kontakteAmTermin({ id: '' }, { '': [anna] })).toEqual([]);
  });
});

describe('kontakteKurz', () => {
  it('nennt offene Namen und zählt private nur', () => {
    expect(kontakteKurz([anna, geheim])).toBe('Anna, 1 privater Kontakt');
    expect(kontakteKurz([geheim, { ...geheim, id: 'k4' }])).toBe('2 private Kontakte');
    expect(kontakteKurz([anna, ben])).toBe('Anna, Ben');
  });
});
