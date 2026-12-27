import { describe, expect, it } from 'vitest';
import type { Aufgabe, Liste } from './aufgaben-bff';
import {
  BEREICH_OHNE,
  BEREICH_PROJEKTE,
  bereichsLeiste,
  fristEtikett,
  fristVorschlaege,
  heuteErledigt,
  heuteTeilen,
  imBereich,
  sortiert,
  sortierungAus,
} from './ueberblick';

// Dieselben Faelle wie UeberblickTest.kt in der App.
const heute = '2026-11-22'; // ein Sonntag
const listen: Liste[] = [
  { id: 'l2', name: 'Haushalt', position: 1 },
  { id: 'l1', name: 'Privat', position: 0 },
  { id: 'l3', name: 'Hobby', position: 2, vertraulich: true },
];
const a = (id: string, mehr: Partial<Aufgabe> = {}): Aufgabe => ({ id, title: id.toUpperCase(), priority: 'mittel', completed: false, ...mehr });

describe('ueberblick', () => {
  it('leiste zeigt bereiche in reihenfolge, projekte und ohne nur wenn etwas offen ist', () => {
    const alle = [a('a', { liste_id: 'l1' }), a('b', { liste_id: 'l1', completed: true }), a('c', { project_id: 'wohnung' })];
    const leiste = bereichsLeiste(alle, listen);
    expect(leiste.map((e) => e.schluessel)).toEqual(['l-l1', 'l-l2', 'l-l3', BEREICH_PROJEKTE]);
    expect(leiste.map((e) => e.offen)).toEqual([1, 0, 0, 1]);
    expect(leiste.find((e) => e.schluessel === 'l-l3')?.vertraulich).toBe(true);
  });

  it('im bereich trennt wie nach bereich', () => {
    const liste = a('a', { liste_id: 'l1' });
    const projekt = a('b', { project_id: 'wohnung' });
    const ohne = a('c');
    expect([liste, projekt, ohne].every((x) => imBereich(x, null))).toBe(true);
    expect(imBereich(liste, 'l-l1')).toBe(true);
    expect(imBereich(projekt, 'l-l1')).toBe(false);
    expect(imBereich(projekt, BEREICH_PROJEKTE)).toBe(true);
    expect(imBereich(ohne, BEREICH_OHNE)).toBe(true);
    expect(imBereich(liste, BEREICH_OHNE)).toBe(false);
  });

  it('alle als eine liste, ueberfaelliges zuerst, dann nach prioritaet oder frist', () => {
    const alle = [
      a('a', { priority: 'hoch', due_date: '2026-11-20' }),
      a('x', { due_date: '2026-11-21' }),
      a('b', { priority: 'hoch', due_date: '2026-11-29' }),
      a('c', { priority: 'hoch', due_date: '2026-11-30' }),
      a('d', { due_date: '2026-11-24' }),
      a('e', { priority: 'niedrig', due_date: '2027-01-10' }),
      a('f', { priority: 'hoch' }),
      a('g', { priority: 'hoch', due_date: '2026-11-23', completed: true }),
    ];
    expect(sortiert(alle, heute, 'prioritaet').map((x) => x.id)).toEqual(['a', 'x', 'b', 'c', 'f', 'd', 'e']);
    expect(sortiert(alle, heute, 'frist').map((x) => x.id)).toEqual(['a', 'x', 'd', 'b', 'c', 'e', 'f']);
  });

  it('nach alter: allein das anlagedatum, ohne datum am ende, gleichstand nach prioritaet', () => {
    const alle = [
      a('ueber', { due_date: '2026-11-20', angelegt_am: '2026-11-10T09:00:00+00:00' }),
      a('alt', { angelegt_am: '2026-11-01T09:00:00+00:00' }),
      a('neu', { angelegt_am: '2026-11-22T07:00:00+00:00' }),
      a('ohne'),
      a('gleich-hoch', { priority: 'hoch', angelegt_am: '2026-11-15T12:00:00+00:00' }),
      a('gleich', { angelegt_am: '2026-11-15T12:00:00+00:00' }),
      a('erledigt', { completed: true, angelegt_am: '2026-10-01T09:00:00+00:00' }),
    ];
    expect(sortiert(alle, heute, 'neueste').map((x) => x.id)).toEqual(['neu', 'gleich-hoch', 'gleich', 'ueber', 'alt', 'ohne']);
    expect(sortiert(alle, heute, 'aelteste').map((x) => x.id)).toEqual(['alt', 'ueber', 'gleich-hoch', 'gleich', 'neu', 'ohne']);
  });

  it('gemerkte sortierung: bekannte werte bleiben, alles andere wird prioritaet', () => {
    expect(['prioritaet', 'frist', 'neueste', 'aelteste'].map(sortierungAus)).toEqual(['prioritaet', 'frist', 'neueste', 'aelteste']);
    expect(sortierungAus(null)).toBe('prioritaet');
    expect(sortierungAus('quatsch')).toBe('prioritaet');
  });

  it('heute zuerst ueberfaelliges und hohes, danach der rest', () => {
    const tag = [
      a('a', { due_date: heute }),
      a('b', { priority: 'hoch', due_date: heute }),
      a('c', { priority: 'niedrig', due_date: '2026-11-20' }),
      a('d', { planned_date: heute, priority: 'niedrig' }),
    ];
    const { zuerst, danach } = heuteTeilen(tag, heute);
    expect(zuerst.map((x) => x.id)).toEqual(['c', 'b']);
    expect(danach.map((x) => x.id)).toEqual(['a', 'd']);
  });

  it('frist vorschlaege ohne doppelte tage', () => {
    expect(fristVorschlaege(heute)).toEqual([
      { name: 'ohne', datum: null },
      { name: 'heute', datum: heute },
      { name: 'Fr 27.', datum: '2026-11-27' },
      { name: 'Monatsende', datum: '2026-11-30' },
    ]);
    expect(fristVorschlaege('2026-11-27').map((v) => v.name)).toEqual(['ohne', 'heute', 'Monatsende', 'Fr 04.']);
    expect(fristVorschlaege('2026-11-30').map((v) => v.name)).toEqual(['ohne', 'heute', 'Fr 04.']);
  });

  it('frist etikett, rot nur was drueber ist', () => {
    const f = (d: string | null) => fristEtikett({ due_date: d }, heute);
    expect(f(null)).toBeNull();
    expect(f('2026-11-20')).toEqual({ text: '2 Tage drüber', d: 'ueber' });
    expect(f('2026-11-21')).toEqual({ text: '1 Tag drüber', d: 'ueber' });
    expect(f(heute)).toEqual({ text: 'bis heute', d: 'bald' });
    expect(f('2026-11-23')).toEqual({ text: 'bis morgen', d: 'bald' });
    expect(f('2026-11-27')).toEqual({ text: 'bis Fr', d: 'bald' });
    expect(f('2026-12-06')).toEqual({ text: 'bis 06.12.', d: 'ruhig' });
  });

  it('heute erledigt nimmt nur heute abgehakte, neueste zuerst', () => {
    const alle = [
      a('a', { completed: true, completed_at: '2026-11-22T08:00:00' }),
      a('b', { completed: true, completed_at: '2026-11-21T20:00:00' }),
      a('c', { completed: true, completed_at: '2026-11-22T10:00:00' }),
      a('d'),
    ];
    expect(heuteErledigt(alle, heute).map((x) => x.id)).toEqual(['c', 'a']);
  });
});
