import { describe, expect, it } from 'vitest';
import { breite, dauer, isoWoche, unterschied, wocheAusAdresse, wocheVersetzt } from './zeitstatistik';

describe('Woche', () => {
  it('rechnet ISO-Wochen auch ueber den Jahreswechsel', () => {
    expect(isoWoche(new Date(2027, 2, 8))).toBe('2027-W10');
    expect(isoWoche(new Date(2026, 11, 31))).toBe('2026-W53');
    expect(isoWoche(new Date(2027, 0, 4))).toBe('2027-W01');
  });
  it('blaettert vor und zurueck', () => {
    expect(wocheVersetzt('2027-W10', -1)).toBe('2027-W09');
    expect(wocheVersetzt('2027-W01', -1)).toBe('2026-W53');
    expect(wocheVersetzt('2026-W53', 1)).toBe('2027-W01');
  });
  it('nimmt aus der Adresse nur eine gueltige Woche', () => {
    const heute = new Date(2027, 2, 10);
    expect(wocheAusAdresse('2027-W05', heute)).toBe('2027-W05');
    expect(wocheAusAdresse('../x', heute)).toBe('2027-W10');
    expect(wocheAusAdresse(null, heute)).toBe('2027-W10');
  });
});

describe('Text', () => {
  it('schreibt Dauer und Unterschied', () => {
    expect(dauer(200)).toBe('3 h 20 min');
    expect(dauer(120)).toBe('2 h');
    expect(dauer(45)).toBe('45 min');
    expect(unterschied(130, 60)).toBe('+1 h 10 min');
    expect(unterschied(30, 60)).toBe('−30 min');
    expect(unterschied(5, 5)).toBe('gleich');
  });
  it('begrenzt die Balkenbreite', () => {
    expect(breite(30, 60)).toBe(50);
    expect(breite(5, 0)).toBe(0);
    expect(breite(90, 60)).toBe(100);
  });
});
