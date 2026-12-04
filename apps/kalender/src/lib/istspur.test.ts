import { describe, expect, it } from 'vitest';
import { istJeTag, istTitel, type IstBlock } from './istspur';

const block = (start: string, ende: string, mehr: Partial<IstBlock> = {}): IstBlock => ({
  start, ende, minuten: 0, art: 'handy', quelle: 'handy', ...mehr,
});

describe('Ist-Spur', () => {
  it('teilt an Mitternacht und laesst Tage ausserhalb weg', () => {
    const jeTag = istJeTag(
      [block('2026-12-03T23:30', '2026-12-04T00:20', { titel: 'Videoportal' })],
      ['2026-12-04'],
    );
    expect(jeTag.get('2026-12-03')).toBeUndefined();
    expect(jeTag.get('2026-12-04')?.map((s) => [s.von, s.bis])).toEqual([[0, 20]]);
  });

  it('nennt das Ziel vor der App und markiert es', () => {
    const b = block('2026-12-04T09:00', '2026-12-04T09:20', { titel: 'Sprachkurs', habit_id: 'h1', habit_name: 'Sprachen', art: 'lernen' });
    expect(istTitel(b)).toBe('Sprachen (Sprachkurs)');
    expect(istJeTag([b], ['2026-12-04']).get('2026-12-04')?.[0]?.ziel).toBe(true);
  });

  it('verwirft Unlesbares und Leeres', () => {
    const jeTag = istJeTag(
      [block('kaputt', '2026-12-04T09:20'), block('2026-12-04T10:00', '2026-12-04T10:00')],
      ['2026-12-04'],
    );
    expect(jeTag.size).toBe(0);
  });
});
