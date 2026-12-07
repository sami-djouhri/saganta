import { describe, expect, it } from 'vitest';
import { alsWochenbudget, dauer, nachOffen, vorschlagMinuten, vorschlagZeit, type BudgetProjekt } from './wochenbudget';

const p = (teil: Partial<BudgetProjekt>): BudgetProjekt => ({
  id: 1, slug: 'a', name: 'A', budget_min: 180, geleistet_min: 0, verplant_min: 0, frei_min: 180, ...teil,
});

describe('alsWochenbudget', () => {
  it('nimmt nur lesbare Antworten', () => {
    expect(alsWochenbudget(null)).toBeNull();
    expect(alsWochenbudget({ detail: 'x' })).toBeNull();
    const w = alsWochenbudget({ projekte: [p({}), p({ slug: 'b', budget_min: 0 })], termine_fehlen: true });
    expect(w?.projekte.map((x) => x.slug)).toEqual(['a']);
    expect(w?.termine_fehlen).toBe(true);
    expect(w?.aufgaben_fehlen).toBe(false);
  });
});

describe('nachOffen', () => {
  it('stellt das mit der meisten freien Zeit nach vorn', () => {
    const r = nachOffen([p({ slug: 'voll', name: 'Voll', frei_min: 0 }), p({ slug: 'viel', name: 'Viel', frei_min: 120 }), p({ slug: 'b', name: 'B', frei_min: 120 })]);
    expect(r.map((x) => x.slug)).toEqual(['b', 'viel', 'voll']);
  });
});

describe('Vorschlag', () => {
  it('eine Stunde, weniger wenn wenig frei, eine Stunde wenn voll', () => {
    expect(vorschlagMinuten(p({ frei_min: 180 }))).toBe(60);
    expect(vorschlagMinuten(p({ frei_min: 30 }))).toBe(30);
    expect(vorschlagMinuten(p({ frei_min: 5 }))).toBe(15);
    expect(vorschlagMinuten(p({ frei_min: 0 }))).toBe(60);
  });
  it('beginnt zur naechsten vollen Stunde und endet vor Mitternacht', () => {
    expect(vorschlagZeit(9, 60)).toEqual({ start: '10:00', ende: '11:00' });
    expect(vorschlagZeit(14, 30)).toEqual({ start: '15:00', ende: '15:30' });
    expect(vorschlagZeit(23, 60)).toEqual({ start: '22:00', ende: '23:00' });
  });
  it('schreibt Dauern wie das ProjectDeck', () => {
    expect(dauer(90)).toBe('1:30 h');
    expect(dauer(120)).toBe('2 h');
    expect(dauer(45)).toBe('45 min');
  });
});
