import { describe, expect, it } from 'vitest';
import type { Aufgabe } from './aufgaben-bff';
import { monatePlus, nachWiedervorlage, vorratOhneWartendes, warteEtikett, wartend, wiedervorlageFelder, wiedervorlagen } from './warten';

const heute = '2026-12-25';
const a = (felder: Partial<Aufgabe>): Aufgabe => ({ id: 'x', title: 'x', priority: 'mittel', completed: false, ...felder });

describe('wartend', () => {
  it('Datum gewinnt wie im Dienst', () => {
    const alle = [
      a({ id: 'morgen', wartet_bis: '2026-12-26', wartet_grund: 'Antwort' }),
      a({ id: 'heute', wartet_bis: '2026-12-25' }),
      a({ id: 'gestern', wartet_bis: '2026-12-24', wartet_grund: 'Antwort' }),
    ];
    // Am Tag selbst wartet sie nicht mehr; der Grund erklaert dann nur.
    expect(wartend(alle, heute)).toEqual(new Set(['morgen']));
  });

  it('wartet auf eine offene Aufgabe, nicht auf eine erledigte', () => {
    const alle = [
      a({ id: 'vorher' }),
      a({ id: 'danach', wartet_auf_id: 'vorher' }),
      a({ id: 'nach-erledigter', wartet_auf_id: 'fertig' }),
      a({ id: 'fertig', completed: true }),
    ];
    expect(wartend(alle, heute)).toEqual(new Set(['danach']));
  });

  it('ein Grund allein wartet, ein leerer nicht', () => {
    expect(wartend([a({ id: 'g', wartet_grund: 'Teil bestellt' }), a({ id: 'leer', wartet_grund: '  ' })], heute)).toEqual(
      new Set(['g']),
    );
  });

  it('erledigte warten nicht', () => {
    expect(wartend([a({ id: 'e', completed: true, wartet_bis: '2027-01-10' })], heute)).toEqual(new Set());
  });
});

describe('vorratOhneWartendes', () => {
  it('nimmt Wartendes aus dem Vorrat', () => {
    const alle = [a({ id: 'frei' }), a({ id: 'spaeter', wartet_bis: '2027-01-10' })];
    expect(vorratOhneWartendes(alle, heute).map((x) => x.id)).toEqual(['frei']);
  });
});

describe('nachWiedervorlage', () => {
  it('fruehe Wiedervorlage zuerst, ohne Datum ans Ende', () => {
    const liste = [
      a({ id: 'ohne', title: 'B', wartet_grund: 'x' }),
      a({ id: 'spaet', wartet_bis: '2027-03-01' }),
      a({ id: 'frueh', wartet_bis: '2027-01-02' }),
    ];
    expect(nachWiedervorlage(liste).map((x) => x.id)).toEqual(['frueh', 'spaet', 'ohne']);
  });
});

describe('warteEtikett', () => {
  it('nennt Datum, Bezug oder Grund wie die App', () => {
    const titel = new Map([['v', 'Angebot vom Maler einholen und vergleichen']]);
    const von = (id: string) => titel.get(id);
    expect(warteEtikett(a({ wartet_bis: '2027-01-03' }), von)).toBe('wartet bis 3.1.');
    expect(warteEtikett(a({ wartet_auf_id: 'v' }), von)).toBe('wartet auf „Angebot vom Maler einholen…“');
    expect(warteEtikett(a({ wartet_auf_id: 'weg' }), von)).toBe('wartet auf „andere Aufgabe“');
    expect(warteEtikett(a({ wartet_grund: ' Teil bestellt ' }), von)).toBe('wartet: Teil bestellt');
  });
});

describe('Wiedervorlage', () => {
  it('rechnet Monate bis zum Monatsende wie plusMonths', () => {
    expect(monatePlus('2027-01-31', 1)).toBe('2027-02-28');
    expect(monatePlus('2026-11-30', 3)).toBe('2027-02-28');
    expect(monatePlus('2026-12-25', 1)).toBe('2027-01-25');
  });

  it('bietet Woche bis drei Monate und Nicht mehr warten', () => {
    const w = Object.fromEntries(wiedervorlagen('2027-01-31').map((x) => [x.text, x.tag]));
    expect(w['In einer Woche']).toBe('2027-02-07');
    expect(w['In einem Monat']).toBe('2027-02-28');
    expect(w['Nicht mehr warten']).toBeNull();
  });
});

describe('wiedervorlageFelder', () => {
  it('setzt nur das Datum', () => {
    expect(wiedervorlageFelder('2027-01-25')).toEqual({ wartet_bis: '2027-01-25' });
  });
  it('leer heisst nicht mehr warten, mit Bezug und Grund', () => {
    expect(wiedervorlageFelder('')).toEqual({ wartet_bis: null, wartet_auf_id: null, wartet_grund: null });
  });
  it('lehnt Unlesbares ab', () => {
    expect(wiedervorlageFelder('morgen')).toEqual({ fehler: 'Datum unlesbar.' });
  });
});
