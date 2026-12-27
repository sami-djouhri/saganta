import { describe, expect, it } from 'vitest';
import { teilMinuten, zeitraumText } from './rueckfragen';

describe('zeitraumText', () => {
  it('nennt heute und gestern beim Namen', () => {
    expect(zeitraumText({ start: '2026-12-05T08:00', ende: '2026-12-05T09:00' }, '2026-12-05')).toBe('heute 08:00–09:00');
    expect(zeitraumText({ start: '2026-12-04T20:30', ende: '2026-12-04T21:07' }, '2026-12-05')).toBe('gestern 20:30–21:07');
  });
  it('nimmt sonst den Wochentag, auch ueber den Monatswechsel', () => {
    expect(zeitraumText({ start: '2026-12-03T16:00', ende: '2026-12-03T16:19' }, '2026-12-05')).toBe('Do 16:00–16:19');
    expect(zeitraumText({ start: '2026-11-30T10:00', ende: '2026-11-30T11:00' }, '2026-12-02')).toBe('Mo 10:00–11:00');
  });
});

describe('teilMinuten', () => {
  it('begrenzt auf das Fenster', () => {
    expect(teilMinuten(20, { minuten: 60 })).toBe(20);
    expect(teilMinuten(0, { minuten: 60 })).toBeNull();
    expect(teilMinuten(61, { minuten: 60 })).toBeNull();
    expect(teilMinuten(NaN, { minuten: 60 })).toBeNull();
  });
});
