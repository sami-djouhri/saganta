import { describe, expect, it } from 'vitest';
import { projektFeld } from './projektfeld';

describe('projektFeld', () => {
  it('legt nur mit gesetztem Projekt an', () => {
    expect(projektFeld('garten', null, false)).toEqual({ projekt: 'garten' });
    expect(projektFeld('', null, false)).toEqual({});
  });
  it('schickt beim Bearbeiten nur Aenderungen, leer loest den Bezug', () => {
    expect(projektFeld('garten', 'garten', true)).toEqual({});
    expect(projektFeld('karten', 'garten', true)).toEqual({ projekt: 'karten' });
    expect(projektFeld('', 'garten', true)).toEqual({ projekt: '' });
  });
  it('laesst ohne alten Wert (Formular ohne Feld) alles stehen', () => {
    expect(projektFeld('', null, true)).toEqual({});
  });
  it('lehnt fremde Werte ab', () => {
    expect(projektFeld('Nicht gueltig', null, false)).toHaveProperty('fehler');
  });
});
