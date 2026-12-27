import { describe, expect, it } from 'vitest';
import {
  alsZeitbudget,
  anfrage,
  geaendert,
  leereAenderung,
  pruefeAnfrage,
  stunden,
  tagKurz,
  warnungTexte,
  wunschMax,
  wunschSumme,
  type ZeitbudgetZeile,
} from './zeitbudget';

const z = (teil: Partial<ZeitbudgetZeile>): ZeitbudgetZeile => ({
  habit_id: 'h1', name: 'Lesen', wunsch_minuten: 120, geplant_minuten: 90,
  sitzung_minuten: 30, sitzung_eingestellt: 30, sitzung_gemessen: false, ...teil,
});

describe('anfrage', () => {
  it('schickt nur Geaendertes und die gespeicherte Woche', () => {
    const a = leereAenderung();
    expect(geaendert(a)).toBe(false);
    expect(anfrage('2026-12-21', a)).toEqual({ woche: '2026-12-21', wuensche: {}, laengen: {} });
    a.fuellgrad = 0;
    a.wuensche.h1 = 180;
    expect(geaendert(a)).toBe(true);
    expect(anfrage('', a)).toEqual({ wuensche: { h1: 180 }, laengen: {}, fuellgrad: 0 });
  });
});

describe('pruefeAnfrage', () => {
  it('nimmt einen gueltigen Rumpf', () => {
    const r = pruefeAnfrage({ woche: '2026-12-21', wuensche: { h1: 240 }, laengen: { h1: 45 }, schlaf_minuten: 450, fuellgrad: 70 });
    expect(r).toEqual({ anfrage: { woche: '2026-12-21', wuensche: { h1: 240 }, laengen: { h1: 45 }, schlaf_minuten: 450, fuellgrad: 70 } });
  });
  it('fehlende Teile sind leer', () => {
    expect(pruefeAnfrage({})).toEqual({ anfrage: { wuensche: {}, laengen: {} } });
  });
  it('weist Grenzverletzungen ab', () => {
    expect(pruefeAnfrage(null)).toHaveProperty('fehler');
    expect(pruefeAnfrage({ schlaf_minuten: 300 })).toHaveProperty('fehler');
    expect(pruefeAnfrage({ fuellgrad: 101 })).toHaveProperty('fehler');
    expect(pruefeAnfrage({ laengen: { h1: 10 } })).toHaveProperty('fehler');
    expect(pruefeAnfrage({ wuensche: { h1: -1 } })).toHaveProperty('fehler');
    expect(pruefeAnfrage({ wuensche: { h1: 1.5 } })).toHaveProperty('fehler');
    expect(pruefeAnfrage({ wuensche: [1] })).toHaveProperty('fehler');
    expect(pruefeAnfrage({ woche: 'morgen' })).toHaveProperty('fehler');
  });
});

describe('alsZeitbudget', () => {
  it('nimmt nur lesbare Antworten', () => {
    expect(alsZeitbudget(null)).toBeNull();
    expect(alsZeitbudget({ detail: 'x' })).toBeNull();
    const a = alsZeitbudget({ woche: '2026-12-21', gewohnheiten: [z({}), { name: 'ohne id' }] });
    expect(a?.gewohnheiten).toHaveLength(1);
    expect(a?.fuellgrad).toBe(70);
    expect(a?.schlaf_minuten).toBe(480);
  });
});

describe('Anzeige', () => {
  it('stunden wie die App', () => {
    expect(stunden(25)).toBe('25 min');
    expect(stunden(105)).toBe('1:45 h');
    expect(stunden(600)).toBe('10:00 h');
  });
  it('Wochenregler waechst mit dem Wunsch', () => {
    expect(wunschMax(120)).toBe(600);
    expect(wunschMax(610)).toBe(660);
  });
  it('ruhende Gewohnheiten zaehlen nur, wenn sie freie Tage fuellen', () => {
    expect(wunschSumme([z({}), z({ habit_id: 'h2', ruht: true }), z({ habit_id: 'h3', ruht: true, fuellt: true })])).toBe(240);
  });
  it('Warnungen ohne Doppel und ohne Unbekanntes', () => {
    expect(warnungTexte(['rest_gekuerzt', 'lernziel:a', 'lernziel:b', 'neu'])).toHaveLength(2);
  });
  it('tagKurz', () => {
    expect(tagKurz('2026-12-21')).toBe('Mo 21.');
    expect(tagKurz('x')).toBe('x');
  });
});
