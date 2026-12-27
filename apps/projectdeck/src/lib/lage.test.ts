import { describe, expect, it } from 'vitest';
import { bewegtText, dieseWoche, epochenTag, tagKurz, wannText } from './lage';

// Gleiche Faelle wie LageLogikTest.kt und AkteLogikTest.kt in feature-projectdeck.
describe('lage', () => {
  it('epochenTag und tagKurz', () => {
    expect(epochenTag('1970-01-01')).toBe(0);
    expect(epochenTag('2025-11-15')).toBe(20407);
    expect(epochenTag('2024-02-28')).toBe(epochenTag('2024-03-01')! - 2);
    expect(epochenTag('kein Datum')).toBeNull();
    expect(tagKurz('2026-11-15')).toBe('So 15.11.');
  });

  it('dieseWoche behaelt ueberfaellige Fristen und laesst Vorbeigegangenes weg', () => {
    const e = [
      { datum: '2026-11-01', art: 'frist', titel: 'alte Frist' },
      { datum: '2026-11-02', art: 'termin', titel: 'alter Termin' },
      { datum: '2026-11-14', art: 'geplant', titel: 'gestern geplant' },
      { datum: '2026-11-14', art: 'meilenstein', titel: 'gestern Meilenstein' },
      { datum: '2026-11-15', art: 'termin', titel: 'heute' },
      { datum: '2026-11-22', art: 'projektfrist', titel: 'in sieben Tagen' },
      { datum: '2026-11-23', art: 'termin', titel: 'in acht Tagen' },
    ];
    expect(dieseWoche(e, '2026-11-15').map((x) => x.titel)).toEqual([
      'alte Frist',
      'gestern Meilenstein',
      'heute',
      'in sieben Tagen',
    ]);
  });

  it('bewegtText nach Abstand', () => {
    expect(bewegtText('2026-12-05', '2026-12-05')).toBe('heute');
    expect(bewegtText('2026-12-04T09:00:00', '2026-12-05')).toBe('gestern');
    expect(bewegtText('2026-11-22', '2026-12-05')).toBe('vor 13 Tagen');
    expect(bewegtText('2026-11-21', '2026-12-05')).toBe(tagKurz('2026-11-21'));
    expect(bewegtText(null, '2026-12-05')).toBeNull();
  });

  it('wannText nennt heute und morgen', () => {
    expect(wannText('2026-12-05', '2026-12-05')).toBe('heute');
    expect(wannText('2026-12-06', '2026-12-05')).toBe('morgen');
    expect(wannText('2026-12-09', '2026-12-05')).toBe(tagKurz('2026-12-09'));
  });
});
