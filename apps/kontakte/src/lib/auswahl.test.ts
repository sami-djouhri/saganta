import { describe, expect, it } from 'vitest';
import { alleGewaehlt, alleSichtbaren, anzahlText, bereinigen, idsAusFeld, umschalten } from './auswahl';

describe('auswahl', () => {
  it('schaltet einzelne Kontakte um, ohne die alte Menge zu ändern', () => {
    const leer = new Set<string>();
    const eins = umschalten(leer, 'a');
    expect([...eins]).toEqual(['a']);
    expect(leer.size).toBe(0);
    expect(umschalten(eins, 'a').size).toBe(0);
  });

  it('wählt alle sichtbaren und lässt unsichtbare stehen', () => {
    const start = new Set(['x']);
    const alle = alleSichtbaren(start, ['a', 'b']);
    expect([...alle].sort()).toEqual(['a', 'b', 'x']);
    expect(alleGewaehlt(alle, ['a', 'b'])).toBe(true);
    // Zweiter Druck: die sichtbaren fallen heraus, x bleibt.
    expect([...alleSichtbaren(alle, ['a', 'b'])]).toEqual(['x']);
    // Teilauswahl wird ergänzt, nicht umgekehrt.
    expect([...alleSichtbaren(new Set(['a']), ['a', 'b'])].sort()).toEqual(['a', 'b']);
    expect(alleGewaehlt(new Set(), [])).toBe(false);
    expect(alleSichtbaren(new Set(), []).size).toBe(0);
  });

  it('wirft Verschwundene aus der Auswahl', () => {
    expect([...bereinigen(new Set(['a', 'weg']), ['a', 'b'])]).toEqual(['a']);
  });

  it('zählt in Worten und liest das Formularfeld', () => {
    expect([anzahlText(1), anzahlText(3)]).toEqual(['1 Kontakt', '3 Kontakte']);
    expect(idsAusFeld(' a, b,,a ')).toEqual(['a', 'b']);
    expect(idsAusFeld(null)).toEqual([]);
  });
});
