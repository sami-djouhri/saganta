import { describe, expect, it } from 'vitest';
import type { KalenderEvent } from '#lib/kalender-bff.ts';
import { jahrAus, jahrMonate, jahrTage, monatsGrenzen, monatsRaster } from './jahr';

const ev = (e: Partial<KalenderEvent>): KalenderEvent => ({ id: 'x', title: 'Probe', ...e }) as KalenderEvent;

describe('Grenzen', () => {
  it('zwoelf Monate, Schaltjahr im Februar', () => {
    expect(jahrMonate(2028)).toHaveLength(12);
    expect(monatsGrenzen('2028-02')).toEqual(['2028-02-01', '2028-02-29']);
    expect(monatsGrenzen('2026-12')).toEqual(['2026-12-01', '2026-12-31']);
  });
  it('jahrAus nimmt nur vierstellige Jahre im Rahmen', () => {
    expect(jahrAus('2027', '2026-12-05')).toBe(2027);
    expect(jahrAus('27', '2026-12-05')).toBe(2026);
    expect(jahrAus(null, '2026-12-05')).toBe(2026);
    expect(jahrAus('3000', '2026-12-05')).toBe(2026);
  });
  it('Raster beginnt am Montag, fremde Tage sind null', () => {
    const r = monatsRaster('2026-12'); // 1.12.2026 ist ein Dienstag
    expect(r[0]).toBeNull();
    expect(r[1]).toBe('2026-12-01');
    expect(r.filter(Boolean)).toHaveLength(31);
  });
});

describe('jahrTage', () => {
  it('zaehlt Termine und mehrtaegige Ganztagestermine je Tag', () => {
    const m = jahrTage([
      ev({ id: 'a', start: '2026-12-01T10:00:00', end: '2026-12-01T11:00:00' }),
      ev({ id: 'b', start: '2026-12-01T12:00:00', end: '2026-12-01T13:00:00' }),
      ev({ id: 'c', all_day: true, start: '2026-12-02', end: '2026-12-04' }),
    ]);
    expect(m.get('2026-12-01')?.anzahl).toBe(2);
    expect(m.get('2026-12-02')?.anzahl).toBe(1);
    expect(m.get('2026-12-03')?.anzahl).toBe(1);
  });
  it('Tagestyp nach Vorrang, Feiertag getrennt und nicht gezaehlt', () => {
    const m = jahrTage([
      ev({ id: 'w', all_day: true, start: '2026-12-24', end: '2026-12-25', calendar_id: 'daytype-arbeit-sami' }),
      ev({ id: 'u', all_day: true, start: '2026-12-24', end: '2026-12-25', calendar_id: 'daytype-urlaub-sami' }),
      ev({ id: 'f', all_day: true, start: '2026-12-25', end: '2026-12-26', title: '1. Weihnachtstag', calendar_id: 'daytype-feiertag-nrw' }),
    ]);
    expect(m.get('2026-12-24')).toEqual({ typ: 'urlaub', feiertag: null, anzahl: 0 });
    expect(m.get('2026-12-25')?.feiertag).toBe('1. Weihnachtstag');
    expect(m.get('2026-12-25')?.anzahl).toBe(0);
  });
  it('derselbe Termin doppelt geliefert zaehlt einmal', () => {
    const a = ev({ id: 'a', start: '2026-03-01T10:00:00', end: '2026-03-01T11:00:00' });
    expect(jahrTage([a, a]).get('2026-03-01')?.anzahl).toBe(1);
  });
});
