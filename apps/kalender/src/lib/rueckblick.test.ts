import { describe, expect, it } from 'vitest';
import { istLeer, rueckblickMoeglich, rumpf, zeilen } from './rueckblick';

const leer = { what_went_well: null, blockers: null, carry_over_to_tomorrow: null, energy_level: null };

describe('istLeer', () => {
  it('kein Rueckblick und nur Leerzeichen gelten als leer', () => {
    expect(istLeer(null)).toBe(true);
    expect(istLeer({ ...leer, blockers: '  ' })).toBe(true);
  });
  it('schon die Energie allein ist ein Eintrag', () => {
    expect(istLeer({ ...leer, energy_level: 'low' })).toBe(false);
  });
});

describe('zeilen', () => {
  it('zeigt nur Eingetragenes und die Energie auf Deutsch', () => {
    expect(zeilen({ ...leer, what_went_well: 'Sport', energy_level: 'high' })).toEqual([
      ['Gut', 'Sport'],
      ['Energie', 'hoch'],
    ]);
  });
});

describe('rumpf', () => {
  it('schickt alle vier Felder, leere als null', () => {
    expect(rumpf({ what_went_well: ' Sport ', blockers: '', energy_level: 'medium' })).toEqual({
      what_went_well: 'Sport',
      blockers: null,
      carry_over_to_tomorrow: null,
      energy_level: 'medium',
    });
  });
  it('verwirft unbekannte Energie und kuerzt lange Texte', () => {
    const r = rumpf({ energy_level: 'sehr', blockers: 'x'.repeat(5000) });
    expect(r.energy_level).toBeNull();
    expect(r.blockers).toHaveLength(4000);
  });
});

describe('rueckblickMoeglich', () => {
  it('heute und frueher ja, morgen nein', () => {
    expect(rueckblickMoeglich('2026-12-05', '2026-12-05')).toBe(true);
    expect(rueckblickMoeglich('2026-11-30', '2026-12-05')).toBe(true);
    expect(rueckblickMoeglich('2026-12-06', '2026-12-05')).toBe(false);
    expect(rueckblickMoeglich('kaputt', '2026-12-05')).toBe(false);
  });
});
