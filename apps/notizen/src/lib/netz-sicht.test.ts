import { describe, expect, it } from 'vitest';
import { ersterTag, freieSchilder, geister, GEIST_BASIS, gruppen, netzLayoutGetrennt, suchTreffer, umgebung } from './netz-sicht';

// Dieselben Fälle stehen in der App (NetzSichtTest.kt): beide Seiten rechnen gleich.

const k = (a: number, b: number, art = 'verbunden') => ({ a, b, art });

describe('umgebung', () => {
  const kanten = [k(1, 2), k(2, 3), k(3, 4), k(-9, 1, 'buch'), k(-9, 4, 'buch'), k(5, 6)];

  it('zählt Schritte und lässt Buchkanten aus', () => {
    expect([...umgebung(1, kanten, 1)].sort()).toEqual([1, 2]);
    expect([...umgebung(1, kanten, 2)].sort()).toEqual([1, 2, 3]);
    expect([...umgebung(1, kanten, 0)]).toEqual([1]);
  });

  it('kennt Notizen ohne Kanten', () => {
    expect([...umgebung(42, kanten, 2)]).toEqual([42]);
  });
});

describe('geister', () => {
  it('ein Knoten je Titel ohne Schreibweise, Kennung nach Sortierung', () => {
    const g = geister([
      { von: 3, titel: 'Zwiebel' },
      { von: 1, titel: 'apfel' },
      { von: 2, titel: 'Apfel ' },
      { von: 1, titel: '  ' },
    ]);
    expect(g.knoten).toEqual([
      { id: GEIST_BASIS, titel: 'apfel', grad: 2 },
      { id: GEIST_BASIS - 1, titel: 'Zwiebel', grad: 1 },
    ]);
    expect(g.kanten).toEqual([
      { a: 1, b: GEIST_BASIS, art: 'offen' },
      { a: 2, b: GEIST_BASIS, art: 'offen' },
      { a: 3, b: GEIST_BASIS - 1, art: 'offen' },
    ]);
  });
});

describe('gruppen', () => {
  it('größte zuerst, Gleichstand nach erster Position', () => {
    expect(gruppen([1, 2, 3, 4, 5, 6], [k(5, 6), k(2, 3), k(3, 4)])).toEqual([[2, 3, 4], [5, 6], [1]]);
  });
});

describe('netzLayoutGetrennt', () => {
  it('legt Gruppen ohne Überlappung nebeneinander, deterministisch', () => {
    const ids = [1, 2, 3, 4, 5, 6, 7, 8];
    const kanten = [k(1, 2), k(2, 3), k(3, 1), k(4, 5), k(5, 6)];
    const eins = netzLayoutGetrennt(ids, kanten);
    expect([...eins.entries()]).toEqual([...netzLayoutGetrennt(ids, kanten).entries()]);
    expect(eins.size).toBe(8);
    const rahmen = (g: number[]) => {
      const p = g.map((id) => eins.get(id)!);
      return { l: Math.min(...p.map((q) => q.x)), r: Math.max(...p.map((q) => q.x)), o: Math.min(...p.map((q) => q.y)), u: Math.max(...p.map((q) => q.y)) };
    };
    const a = rahmen([1, 2, 3]);
    const b = rahmen([4, 5, 6]);
    const getrennt = a.r < b.l || b.r < a.l || a.u < b.o || b.u < a.o;
    expect(getrennt).toBe(true);
    for (const p of eins.values()) expect(Number.isFinite(p.x) && Number.isFinite(p.y)).toBe(true);
  });

  it('wird hochkant schmaler', () => {
    const ids = Array.from({ length: 30 }, (_, i) => i + 1);
    const breit = netzLayoutGetrennt(ids, [], { seitenverhaeltnis: 2 });
    const hoch = netzLayoutGetrennt(ids, [], { seitenverhaeltnis: 0.5 });
    const weite = (m: Map<number, { x: number }>) => Math.max(...[...m.values()].map((p) => p.x));
    expect(weite(hoch)).toBeLessThan(weite(breit));
  });
});

describe('freieSchilder', () => {
  it('höherer Rang gewinnt, Überlappendes fällt weg', () => {
    const s = (id: number, x: number, y: number, rang: number) => ({ id, x, y, breite: 40, hoehe: 12, rang });
    const frei = freieSchilder([s(1, 0, 0, 1), s(2, 10, 5, 5), s(3, 100, 0, 0), s(4, 0, 30, 0)]);
    expect([...frei.keys()].sort()).toEqual([2, 3, 4]);
  });

  it('weicht Punkten aus', () => {
    const frei = freieSchilder([{ id: 1, x: 0, y: 0, breite: 40, hoehe: 12, rang: 9 }], 2, [{ x: 15, y: 4, breite: 8, hoehe: 8 }]);
    expect(frei.size).toBe(0);
  });

  it('weicht nach oben aus, wenn unten belegt ist', () => {
    const frei = freieSchilder(
      [{ id: 1, x: 0, y: 0, yOben: -30, breite: 40, hoehe: 12, rang: 9 }],
      2,
      [{ x: 15, y: 4, breite: 8, hoehe: 8 }],
    );
    expect([...frei.entries()]).toEqual([[1, -30]]);
  });
});

describe('suchTreffer', () => {
  it('Anfang vor Mitte, dann Verbindungen', () => {
    const n = [
      { id: 1, titel: 'Mein Garten', grad: 5 },
      { id: 2, titel: 'Garten Plan', grad: 1 },
      { id: 3, titel: 'garten', grad: 2 },
      { id: 4, titel: 'Keller', grad: 9 },
    ];
    expect(suchTreffer(n, ' GARTEN')).toEqual([3, 2, 1]);
    expect(suchTreffer(n, '')).toEqual([]);
  });
});

describe('ersterTag', () => {
  it('alphabetisch ohne Schreibweise', () => {
    expect(ersterTag(['zett', 'Arbeit', 'beta'])).toBe('Arbeit');
    expect(ersterTag([])).toBeNull();
  });
});
