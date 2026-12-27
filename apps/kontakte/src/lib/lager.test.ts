import { describe, expect, it } from 'vitest';
import { lagerKoepfe, zurWahl } from './lager';

describe('lagerKoepfe', () => {
  it('erlaubt nur das Lager, mit Credentials', () => {
    const k = lagerKoepfe('https://lager.home.arpa');
    expect(k['Access-Control-Allow-Origin']).toBe('https://lager.home.arpa');
    expect(k['Access-Control-Allow-Credentials']).toBe('true');
  });

  it('gibt fremden Herkuenften nichts frei', () => {
    for (const o of ['https://evil.example.invalid', 'http://lager.home.arpa',
                     'https://karten.home.arpa', null]) {
      expect(lagerKoepfe(o)['Access-Control-Allow-Origin']).toBeUndefined();
    }
  });
});

describe('zurWahl', () => {
  it('liefert nur Kennung und Name, verschluesselte ohne Namen am Ende', () => {
    const w = zurWahl([
      { id: 'c', name: '', chiffre: '{"v":1}' },
      { id: 'b', name: 'Zora', chiffre: null },
      { id: 'a', name: 'Ärger GmbH', chiffre: null },
    ]);
    expect(w).toEqual([{ id: 'a', name: 'Ärger GmbH' }, { id: 'b', name: 'Zora' }, { id: 'c', name: null }]);
    expect(Object.keys(w[0] ?? {})).toEqual(['id', 'name']);
  });
});
