import { describe, expect, it } from 'vitest';
import type { KalenderEvent } from './kalender-bff';
import { agendaTage, agendaZeit, jetztIndex } from './agenda';
import { endMinuteOfDay, isMultiDay, timeCol } from './cal';

// Zeiten mit Versatz: der Testlauf kennt die Zone des Prozesses nicht.
const t = (id: string, start: string, end: string, x: Partial<KalenderEvent> = {}): KalenderEvent => ({
  id,
  title: id,
  start_at: start,
  end_at: end,
  calendar_id: 'k',
  ...x,
});

describe('Termin bis Mitternacht', () => {
  const abend = t('abend', '2026-12-20T22:00:00+01:00', '2026-12-21T00:00:00+01:00');
  it('gilt nicht als mehrtaegig', () => {
    expect(isMultiDay(abend)).toBe(false);
    expect(timeCol(abend)).toBe('22:00–00:00');
  });
  it('endet in der Woche bei Minute 1440', () => {
    expect(endMinuteOfDay(abend)).toBe(1440);
  });
  it('ein Ende um 00:30 danach bleibt mehrtaegig', () => {
    expect(isMultiDay(t('x', '2026-12-20T22:00:00+01:00', '2026-12-21T00:30:00+01:00'))).toBe(true);
  });
  it('ein Ende zwei Tage spaeter um Mitternacht bleibt mehrtaegig', () => {
    expect(isMultiDay(t('x', '2026-12-20T22:00:00+01:00', '2026-12-22T00:00:00+01:00'))).toBe(true);
  });
});

describe('agendaTage', () => {
  it('legt Mehrtaegiges an jeden Tag, ab dem Fensterbeginn', () => {
    const urlaub = t('urlaub', '2026-12-18', '2026-12-22', { all_day: true });
    const tage = agendaTage([urlaub], '2026-12-20', '2026-12-26');
    expect(tage.map(([tag]) => tag)).toEqual(['2026-12-20', '2026-12-21', '2026-12-22']);
    expect(tage.map(([, e]) => `${e[0]!.tagNr}/${e[0]!.tageGesamt}`)).toEqual(['3/5', '4/5', '5/5']);
  });
  it('schneidet am Fensterende ab', () => {
    const lang = t('lang', '2026-12-20', '2026-12-30', { all_day: true });
    expect(agendaTage([lang], '2026-12-20', '2026-12-21')).toHaveLength(2);
  });
  it('setzt Fortsetzungen vor die Termine mit Uhrzeit', () => {
    const reise = t('reise', '2026-12-19T18:00:00+01:00', '2026-12-21T10:00:00+01:00');
    const frueh = t('frueh', '2026-12-20T08:00:00+01:00', '2026-12-20T09:00:00+01:00');
    const liste = agendaTage([frueh, reise], '2026-12-20', '2026-12-20')[0]![1];
    expect(liste.map((e) => e.ev.id)).toEqual(['reise', 'frueh']);
    expect(agendaZeit(liste[0]!)).toEqual(['ganztags', 'Tag 2/3']);
  });
  it('nennt am ersten und letzten Tag Beginn und Ende', () => {
    const reise = t('reise', '2026-12-19T18:00:00+01:00', '2026-12-21T10:00:00+01:00');
    const tage = agendaTage([reise], '2026-12-19', null);
    expect(agendaZeit(tage[0]![1][0]!)).toEqual(['ab 18:00', 'Tag 1/3']);
    expect(agendaZeit(tage[2]![1][0]!)).toEqual(['bis 10:00', 'Tag 3/3']);
  });
  it('fuehrt eine doppelt gelieferte Kennung je Tag nur einmal', () => {
    const a = t('a', '2026-12-20T08:00:00+01:00', '2026-12-20T09:00:00+01:00');
    expect(agendaTage([a, a], '2026-12-20', null)[0]![1]).toHaveLength(1);
  });
  it('Termin bis Mitternacht steht nur am Starttag', () => {
    const abend = t('abend', '2026-12-20T22:00:00+01:00', '2026-12-21T00:00:00+01:00');
    expect(agendaTage([abend], '2026-12-20', null).map(([tag]) => tag)).toEqual(['2026-12-20']);
  });
});

describe('jetztIndex', () => {
  const tag = agendaTage(
    [
      t('ganz', '2026-12-20', '2026-12-20', { all_day: true }),
      t('vorbei', '2026-12-20T08:00:00+01:00', '2026-12-20T09:00:00+01:00'),
      t('spaeter', '2026-12-20T18:00:00+01:00', '2026-12-20T19:00:00+01:00'),
    ],
    '2026-12-20',
    null,
  )[0]![1];
  const um = (hhmm: string) => Date.parse(`2026-12-20T${hhmm}:00+01:00`);
  it('steht vor dem ersten Termin, der noch nicht begonnen hat', () => {
    expect(jetztIndex(tag, um('12:00'))).toBe(2);
  });
  it('steht am Ende, wenn alles begonnen hat', () => {
    expect(jetztIndex(tag, um('20:00'))).toBe(3);
  });
  it('steht nach den Ganztaegigen, wenn noch alles kommt', () => {
    expect(jetztIndex(tag, um('06:00'))).toBe(1);
  });
  it('fehlt an einem Tag nur mit Ganztaegigem', () => {
    expect(jetztIndex([tag[0]!], um('12:00'))).toBeNull();
  });
});
