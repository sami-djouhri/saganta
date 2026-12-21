import { describe, expect, it } from 'vitest';
import { woAus, woEtikett } from './wo';

describe('woAus', () => {
  it('leer heisst egal und leert beide Felder', () => {
    expect(woAus('', 'Baumarkt')).toEqual({ wo: null, ort_name: null });
    expect(woAus(null, null)).toEqual({ wo: null, ort_name: null });
  });
  it('verwirft den Ortsnamen ausser bei ort, wie der Dienst', () => {
    expect(woAus('unterwegs', 'Baumarkt')).toEqual({ wo: 'unterwegs', ort_name: null });
    expect(woAus('telefon', null)).toEqual({ wo: 'telefon', ort_name: null });
  });
  it('verlangt bei ort einen Namen', () => {
    expect(woAus('ort', '  ')).toEqual({ fehler: 'Ein bestimmter Ort braucht einen Namen.' });
    expect(woAus('ort', ' Baumarkt ')).toEqual({ wo: 'ort', ort_name: 'Baumarkt' });
    expect(woAus('ort', 'x'.repeat(101))).toHaveProperty('fehler');
  });
  it('lehnt Unbekanntes ab', () => {
    expect(woAus('keller', null)).toHaveProperty('fehler');
  });
});

describe('woEtikett', () => {
  it('nennt den Ort oder nichts', () => {
    expect(woEtikett('unterwegs', null)).toBe('⇢ unterwegs');
    expect(woEtikett('ort', 'Baumarkt')).toBe('⌖ Baumarkt');
    expect(woEtikett('ort', null)).toBeNull();
    expect(woEtikett(null, null)).toBeNull();
    expect(woEtikett('quatsch', null)).toBeNull();
  });
});
