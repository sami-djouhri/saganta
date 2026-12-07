import { describe, expect, it } from 'vitest';
import { budgetZeile, dauer, satz, stundenLesen, stundenText, tageSeit, zuletzt } from './verwaltung';
import type { LogbuchEintrag } from './types';

const e = (teil: Partial<LogbuchEintrag>): LogbuchEintrag => ({
  id: 'l1', art: 'eintrag', datum: '2026-12-01', text: null, alt: null, neu: null, zeit: null, loeschbar: false, ...teil,
});

describe('dauer', () => {
  it('schreibt wie die App', () => {
    expect(dauer(0)).toBe('0 min');
    expect(dauer(45)).toBe('45 min');
    expect(dauer(120)).toBe('2 h');
    expect(dauer(90)).toBe('1:30 h');
    expect(dauer(-5)).toBe('0 min');
  });
});

describe('satz', () => {
  it('uebersetzt Vermerke', () => {
    expect(satz(e({ art: 'angelegt' }))).toBe('Projekt angelegt');
    expect(satz(e({ art: 'schritt', neu: 'Angebot schreiben' }))).toBe('Nächster Schritt: Angebot schreiben');
    expect(satz(e({ art: 'schritt' }))).toBe('Nächster Schritt entfernt');
    expect(satz(e({ art: 'budget', neu: '90' }))).toBe('Wochenbudget: 1:30 h');
    expect(satz(e({ art: 'budget', neu: null }))).toBe('Wochenbudget entfernt');
    expect(satz(e({ art: 'erledigt', text: 'Logo', dauer_min: 30 }))).toBe('Erledigt: Logo (30 min)');
    expect(satz(e({ art: 'erledigt', text: 'Logo' }))).toBe('Erledigt: Logo');
    expect(satz(e({ art: 'durchsicht', text: '  ' }))).toBe('Durchsicht');
    expect(satz(e({ art: 'eintrag', text: 'Entschieden: kein Shop' }))).toBe('Entschieden: kein Shop');
  });
  it('zeigt einen unbekannten Status roh statt leer', () => {
    expect(satz(e({ art: 'status', alt: null, neu: 'gibtsnicht' }))).toBe('Status: gibtsnicht');
  });
});

describe('budgetZeile', () => {
  it('ohne Budget keine Zeile', () => expect(budgetZeile(0, 30)).toBeNull());
  it('mit Budget', () => expect(budgetZeile(180, 90)).toBe('diese Woche 1:30 h von 3 h verplant'));
});

describe('stundenLesen', () => {
  it('liest die Schreibweisen der App', () => {
    expect(stundenLesen('')).toBe(0);
    expect(stundenLesen('2')).toBe(120);
    expect(stundenLesen('1,5')).toBe(90);
    expect(stundenLesen('1.5 h')).toBe(90);
    expect(stundenLesen('1:30')).toBe(90);
  });
  it('lehnt Unlesbares ab', () => {
    expect(stundenLesen('abc')).toBeNull();
    expect(stundenLesen('1:75')).toBeNull();
    expect(stundenLesen('-2')).toBeNull();
    expect(stundenLesen('200')).toBeNull();
  });
  it('ist die Umkehrung von stundenText', () => {
    for (const m of [0, 30, 60, 90, 240]) expect(stundenLesen(stundenText(m))).toBe(m);
  });
});

describe('tageSeit und zuletzt', () => {
  it('zaehlt Kalendertage', () => {
    expect(tageSeit('2026-11-29', '2026-12-01')).toBe(2);
    expect(tageSeit(null, '2026-12-01')).toBeNull();
    expect(zuletzt(0)).toBe('zuletzt gearbeitet heute');
    expect(zuletzt(1)).toBe('zuletzt gearbeitet gestern');
    expect(zuletzt(5)).toBe('zuletzt gearbeitet vor 5 Tagen');
    expect(zuletzt(null)).toBe('noch keine Arbeit gezählt');
  });
});
