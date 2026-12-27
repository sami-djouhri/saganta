import { describe, expect, it } from 'vitest';
import { tagesbeginn, zaehlerAusListe, zaehlerFrage } from './zaehler';

describe('tagesbeginn', () => {
  it('Winter: 00:00 Berlin ist 23:00 UTC des Vortags', () => {
    expect(tagesbeginn(new Date('2026-12-08T10:15:00Z'))).toBe('2026-12-07T23:00:00.000Z');
  });
  it('Sommer: 00:00 Berlin ist 22:00 UTC des Vortags', () => {
    expect(tagesbeginn(new Date('2026-07-01T00:30:00Z'))).toBe('2026-06-30T22:00:00.000Z');
  });
  it('kurz vor Mitternacht UTC gehört in Berlin schon zum nächsten Tag', () => {
    expect(tagesbeginn(new Date('2026-12-08T23:30:00Z'))).toBe('2026-12-08T23:00:00.000Z');
  });
});

describe('zaehlerFrage', () => {
  it('behält die Filter, verliert Deckel, Reihenfolge und Knöpfe', () => {
    const f = new URLSearchParams('q=x&tag=a&hat=angeheftet&limit=500&sortierung=titel&nur_offen=true&geaendert_ab=2026');
    const z = zaehlerFrage(f, '2026-12-07T23:00:00.000Z');
    expect(Object.fromEntries(z)).toEqual({ q: 'x', tag: 'a', hat: 'angeheftet', heute_ab: '2026-12-07T23:00:00.000Z' });
  });
});

describe('zaehlerAusListe', () => {
  it('zählt wie bisher die geladenen Notizen', () => {
    const z = zaehlerAusListe(
      [
        { angeheftet: true, geaendert_am: 'h', aufgaben_offen: 1 },
        { angeheftet: false, geaendert_am: 'g', aufgaben_offen: null },
      ],
      (n) => n.geaendert_am === 'h',
    );
    expect(z).toEqual({ alle: 2, offen: 1, angeheftet: 1, heute: 1 });
  });
});
