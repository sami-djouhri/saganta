import { describe, expect, it } from 'vitest';
import { einzelKennung } from './terminkennung';
import type { KalenderEvent } from './kalender-bff';

const basis = { title: 'Zahnarzt', start: '2026-12-07T10:00:00', end: '2026-12-07T11:00:00' } as KalenderEvent;

describe('einzelKennung', () => {
  it('gibt dem Einzeltermin die schlichte Kennung und merkt sich die alte', () => {
    const ev = einzelKennung({ ...basis, id: 'abc::2026-12-07', series_id: 'abc' });
    expect(ev.id).toBe('abc');
    expect(ev.vorkommen_id).toBe('abc::2026-12-07');
  });
  it('laesst Serien-Vorkommen und schlichte Kennungen stehen', () => {
    const serie = { ...basis, id: 'abc::2026-12-07', series_id: 'abc', recurrence_rule: 'FREQ=WEEKLY' };
    expect(einzelKennung(serie)).toBe(serie);
    const schlicht = { ...basis, id: 't1' };
    expect(einzelKennung(schlicht)).toBe(schlicht);
  });
});
