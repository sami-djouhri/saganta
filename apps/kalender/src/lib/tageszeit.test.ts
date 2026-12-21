import { describe, expect, it } from 'vitest';
import type { KalenderEvent } from './kalender-bff';
import { dauerKurzText, tageszeit } from './tageszeit';

const t = (id: string, von: string, bis: string, x: Partial<KalenderEvent> = {}): KalenderEvent => ({
  id,
  title: id,
  start_at: `2026-12-21T${von}:00+01:00`,
  end_at: bis === '24:00' ? '2026-12-22T00:00:00+01:00' : `2026-12-21T${bis}:00+01:00`,
  ...x,
});

describe('tageszeit', () => {
  it('zaehlt Ueberschneidungen einmal', () => {
    const z = tageszeit([t('a', '09:00', '11:00'), t('b', '10:00', '12:00')], '2026-12-21');
    expect(z.verplant).toBe(180);
    expect(z.frei).toBe(14 * 60 - 180);
  });
  it('rechnet heute frei erst ab jetzt', () => {
    const z = tageszeit([t('a', '09:00', '10:00'), t('b', '15:00', '16:00')], '2026-12-21', 14 * 60);
    expect(z.frei).toBe(7 * 60 - 60);
  });
  it('zaehlt Abendtermine als verplant, aber nicht gegen den wachen Tag', () => {
    const z = tageszeit([t('a', '22:00', '24:00')], '2026-12-21');
    expect(z.verplant).toBe(120);
    expect(z.frei).toBe(14 * 60);
  });
  it('laesst Ganztaegiges und andere Tage aus', () => {
    const z = tageszeit(
      [t('g', '00:00', '24:00', { all_day: true }), { ...t('x', '09:00', '10:00'), start_at: '2026-12-22T09:00:00+01:00' }],
      '2026-12-21',
    );
    expect(z).toEqual({ verplant: 0, frei: 14 * 60 });
  });
  it('formatiert kurz', () => {
    expect(dauerKurzText(330)).toBe('5 h 30');
    expect(dauerKurzText(120)).toBe('2 h');
    expect(dauerKurzText(45)).toBe('45 min');
  });
});
