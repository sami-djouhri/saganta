import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { KATEGORIE_HEX, hausfarbe, inhaltsfarbe, kategorie, kategorieFarbe, kategorieStil } from './kategorie';

describe('KATEGORIE_HEX', () => {
  it('stimmt mit --dunkel-kat-* in theme.css ueberein', () => {
    const css = readFileSync(new URL('../../design-tokens/src/theme.css', import.meta.url), 'utf8');
    const werte = [...css.matchAll(/--dunkel-kat-(\d): (\d+) (\d+) (\d+);/g)].map(
      (m) => '#' + [m[2], m[3], m[4]].map((v) => Number(v).toString(16).padStart(2, '0')).join('').toUpperCase(),
    );
    expect(werte).toEqual([...KATEGORIE_HEX]);
  });
});

describe('kategorie', () => {
  it('ist stabil, ohne Ruecksicht auf Gross-/Kleinschreibung und Rand', () => {
    expect(kategorie('Familie')).toBe(kategorie('  familie '));
    expect(kategorie('')).toBe(1);
  });
  it('liegt immer in 1..8', () => {
    for (const n of ['Arbeit', 'Schule', 'Urlaub', 'Küche', 'Keller', 'garten', 'x'.repeat(500)]) {
      expect(kategorie(n)).toBeGreaterThanOrEqual(1);
      expect(kategorie(n)).toBeLessThanOrEqual(8);
    }
  });
  it('rechnet wie die Kotlin-Fassung (Festwerte, gleich in KategorieTest.kt)', () => {
    expect(kategorie('Familie')).toBe(2);
    expect(kategorie('Arbeit')).toBe(8);
    expect(kategorie('Küche')).toBe(8);
  });
});

describe('hausfarbe', () => {
  it('hebt alte Notizbuch-Farben auf die Kategorien, laesst Fremdes stehen', () => {
    expect(hausfarbe('#2563eb')).toBe('#7AA2FF');
    expect(hausfarbe('#DC2626')).toBe('#FF8FA3');
    expect(hausfarbe('#123456')).toBe('#123456');
  });
});

describe('inhaltsfarbe', () => {
  it('nimmt die gespeicherte Farbe, sonst die Kategorie aus dem Namen', () => {
    expect(inhaltsfarbe('garten', '#0891B2')).toBe('#6CC6F0');
    expect(inhaltsfarbe('garten', null)).toBe(kategorieFarbe(kategorie('garten')));
  });
});

describe('kategorieFarbe', () => {
  it('bricht ausserhalb von 1..8 um', () => {
    expect(kategorieFarbe(9)).toBe('rgb(var(--saganta-kat-1))');
    expect(kategorieFarbe(0)).toBe('rgb(var(--saganta-kat-8))');
    expect(kategorieFarbe(3, 0.4)).toBe('rgb(var(--saganta-kat-3) / 0.4)');
  });
  it('baut einen Stil mit Text, Flaeche und Rand', () => {
    expect(kategorieStil(2)).toContain('color: rgb(var(--saganta-kat-2))');
    expect(kategorieStil(2)).toContain('/ 0.14');
  });
});
