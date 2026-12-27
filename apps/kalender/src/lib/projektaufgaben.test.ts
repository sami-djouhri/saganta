import { describe, expect, it } from 'vitest';
import { offeneAufgaben } from './projektaufgaben';

const a = (id: string, extra: Record<string, unknown> = {}) => ({ id, titel: `T ${id}`, prioritaet: 'mittel', faellig: null, erledigt: false, ...extra });

describe('offeneAufgaben', () => {
  it('sortiert ueberfaellig, dann Prioritaet, dann Faelligkeit', () => {
    const liste = offeneAufgaben(
      [
        a('ohne'),
        a('spaeter', { faellig: '2026-12-10' }),
        a('hoch', { prioritaet: 'hoch' }),
        a('alt', { faellig: '2026-11-20', prioritaet: 'niedrig' }),
        a('frueher', { faellig: '2026-12-01' }),
      ],
      '2026-11-29',
    );
    expect(liste.aufgaben.map((x) => x.id)).toEqual(['alt', 'hoch', 'frueher', 'spaeter', 'ohne']);
    expect(liste.aufgaben[0]!.ueberfaellig).toBe(true);
    expect(liste.weitere).toBe(0);
  });

  it('laesst Erledigte und kaputte Zeilen weg, unbekannte Prioritaet wird mittel', () => {
    const liste = offeneAufgaben([a('x', { erledigt: true }), { titel: 'ohne id' }, null, a('y', { prioritaet: 'dringend' })], '2026-11-29');
    expect(liste.aufgaben).toEqual([{ id: 'y', titel: 'T y', prioritaet: 'mittel', faellig: null, ueberfaellig: false }]);
  });

  it('kappt und zaehlt den Rest', () => {
    const liste = offeneAufgaben(Array.from({ length: 11 }, (_, i) => a(String(i))), '2026-11-29', 8);
    expect(liste.aufgaben).toHaveLength(8);
    expect(liste.weitere).toBe(3);
  });

  it('nimmt eine kaputte Antwort als leer', () => {
    expect(offeneAufgaben({ detail: 'x' }, '2026-11-29')).toEqual({ aufgaben: [], weitere: 0 });
  });
});
