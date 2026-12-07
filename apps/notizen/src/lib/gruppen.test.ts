import { describe, expect, it } from 'vitest';
import { alsDatum, gruppieren, standVon } from './gruppen';
import type { NotizKurz } from './types';

function notiz(id: number, geaendert: string, angeheftet = false): NotizKurz {
  return {
    id,
    titel: `N${id}`,
    ausschnitt: '',
    tags: [],
    notizbuch_id: null,
    angeheftet,
    archiviert: false,
    anzahl_anhaenge: 0,
    anzahl_verknuepfungen: 0,
    anzahl_freigaben: 0,
    erstellt_am: geaendert,
    geaendert_am: geaendert,
  };
}

const JETZT = new Date(2026, 10, 22, 10, 0);

describe('gruppieren', () => {
  it('teilt in Angeheftet, Heute, Diese Woche und Monate', () => {
    const g = gruppieren(
      [
        notiz(1, new Date(2026, 10, 22, 9).toISOString(), true),
        notiz(2, new Date(2026, 10, 22, 8).toISOString()),
        notiz(3, new Date(2026, 10, 17, 8).toISOString()),
        notiz(4, new Date(2026, 10, 3).toISOString()),
        notiz(5, new Date(2026, 9, 12).toISOString()),
        notiz(6, new Date(2026, 7, 1).toISOString()),
        notiz(7, new Date(2025, 10, 1).toISOString()),
      ],
      JETZT,
    );
    expect(g.map((x) => [x.titel, x.notizen.map((n) => n.id), x.offen])).toEqual([
      ['Angeheftet', [1], true],
      ['Heute', [2], true],
      ['Diese Woche', [3], true],
      ['November', [4], true],
      ['Oktober', [5], true],
      ['August', [6], false],
      ['November 2025', [7], false],
    ]);
  });

  it('am Sonntag gehört der Montag davor zur Woche, am Montag danach nicht mehr', () => {
    const montagFrueh = notiz(1, new Date(2026, 10, 16, 0, 30).toISOString());
    expect(gruppieren([montagFrueh], new Date(2026, 10, 22, 20))[0]?.titel).toBe('Diese Woche');
    expect(gruppieren([montagFrueh], new Date(2026, 10, 23, 8))[0]?.titel).toBe('November');
  });

  it('die Reihenfolge hängt nicht an der Folge der Notizen', () => {
    const g = gruppieren(
      [
        notiz(1, new Date(2026, 7, 1).toISOString()),
        notiz(2, new Date(2026, 9, 12).toISOString()),
        notiz(3, new Date(2026, 10, 22, 8).toISOString()),
        notiz(4, new Date(2025, 11, 1).toISOString(), true),
      ],
      JETZT,
    );
    expect(g.map((x) => x.titel)).toEqual(['Angeheftet', 'Heute', 'Oktober', 'August']);
  });

  it('ein kaputtes Datum landet in einer eigenen, zugeklappten Gruppe', () => {
    const g = gruppieren([notiz(1, 'kein-datum')], JETZT);
    expect(g).toEqual([expect.objectContaining({ titel: 'Ohne Datum', offen: false })]);
  });
});

describe('alsDatum', () => {
  it('liest naive Zeiten als UTC, mit Zone unverändert', () => {
    expect(alsDatum('2026-11-22T23:30:00').toISOString()).toBe('2026-11-22T23:30:00.000Z');
    expect(alsDatum('2026-11-22T23:30:00+01:00').toISOString()).toBe('2026-11-22T22:30:00.000Z');
  });
});

describe('standVon', () => {
  it('rechnet den Anteil erledigter', () => {
    expect(standVon({ aufgaben_offen: 1, aufgaben_erledigt: 1 })).toEqual({ prozent: 50, offen: 1, erledigt: 1, voll: false });
    expect(standVon({ aufgaben_offen: 0, aufgaben_erledigt: 2 })?.voll).toBe(true);
  });

  it('kein Ring ohne Aufgaben oder bei unbekanntem Stand', () => {
    expect(standVon({ aufgaben_offen: 0, aufgaben_erledigt: 0 })).toBeNull();
    expect(standVon({ aufgaben_offen: null, aufgaben_erledigt: null })).toBeNull();
    expect(standVon({})).toBeNull();
  });
});
