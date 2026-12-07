import { describe, expect, it } from 'vitest';
import { anteil, neuesZiel, terminText, terminZuruecknehmen, zielAendern } from './lernziel';

function formular(felder: Record<string, string>): FormData {
  const fd = new FormData();
  for (const [k, v] of Object.entries(felder)) fd.set(k, v);
  return fd;
}

describe('neuesZiel', () => {
  it('ohne Termin: Wochenstunden und Erinnerung gehen mit', () => {
    const r = neuesZiel(formular({ titel: 'Praktische Prüfung', stunden_bedarf: '10', wochen_stunden: '2', erinnerung_wochen: '1', habit_id: 'h1' }));
    expect(r).toEqual({ daten: { titel: 'Praktische Prüfung', stunden_bedarf: 10, stunden_vorher: 0, habit_id: 'h1', wochen_stunden: 2, erinnerung_wochen: 1 } });
  });

  it('ohne Termin und ohne Wochenstunden: Fehler', () => {
    expect(neuesZiel(formular({ titel: 'Praxis', stunden_bedarf: '10' }))).toEqual({ fehler: 'Ohne Termin: Stunden pro Woche angeben.' });
  });

  it('mit Termin: keine Wochenstunden, keine Erinnerung', () => {
    const r = neuesZiel(formular({ titel: 'A+', stunden_bedarf: '50', pruefung: '2027-02-26', wochen_stunden: '2' }));
    expect(r).toEqual({ daten: { titel: 'A+', stunden_bedarf: 50, stunden_vorher: 0, pruefung: '2027-02-26' } });
  });

  it('Komma als Dezimalzeichen, unsinnige Werte abgelehnt', () => {
    const r = neuesZiel(formular({ titel: 'X', stunden_bedarf: '7,5', wochen_stunden: '1,5' }));
    expect('daten' in r && r.daten.stunden_bedarf).toBe(7.5);
    expect(neuesZiel(formular({ titel: 'X', stunden_bedarf: 'viel', wochen_stunden: '2' }))).toHaveProperty('fehler');
    expect(neuesZiel(formular({ titel: 'X', stunden_bedarf: '5', pruefung: '26.02.2027' }))).toEqual({ fehler: 'Datum ungültig.' });
  });
});

describe('zielAendern', () => {
  it('nur gefuellte Felder gehen mit', () => {
    expect(zielAendern(formular({ pruefung: '2027-01-20', titel: '', stunden_bedarf: '' }))).toEqual({ daten: { pruefung: '2027-01-20' } });
  });

  it('schon gelernt darf 0 sein, Bedarf nicht', () => {
    expect(zielAendern(formular({ stunden_vorher: '0' }))).toEqual({ daten: { stunden_vorher: 0 } });
    expect(zielAendern(formular({ stunden_bedarf: '0' }))).toHaveProperty('fehler');
  });
});

describe('terminText', () => {
  const heute = new Date(2026, 10, 25);
  it('Termin folgt', () => expect(terminText({ pruefung: null }, heute)).toBe('Termin folgt'));
  it('Wochen und Tage', () => {
    expect(terminText({ pruefung: '2027-02-26' }, heute)).toBe('26.02.2027 · noch 13 Wochen');
    expect(terminText({ pruefung: '2026-11-30' }, heute)).toBe('30.11.2026 · noch 5 Tage');
    expect(terminText({ pruefung: '2026-11-25' }, heute)).toBe('25.11.2026 · heute');
    expect(terminText({ pruefung: '2026-11-24' }, heute)).toBe('24.11.2026');
  }, 30_000);
});

describe('anteil', () => {
  it('begrenzt auf 0 bis 100', () => {
    expect(anteil({ gelernt_stunden: 2.5, stunden_bedarf: 10 })).toBe(25);
    expect(anteil({ gelernt_stunden: 12, stunden_bedarf: 10 })).toBe(100);
  });
});

describe('terminZuruecknehmen', () => {
  const fd = (werte: Record<string, string>) => {
    const f = new FormData();
    for (const [k, v] of Object.entries(werte)) f.set(k, v);
    return f;
  };
  it('schickt Termin folgt mit Pensum und Erinnerung', () => {
    expect(terminZuruecknehmen(fd({ wochen_stunden: '2,5', erinnerung_wochen: '2' }))).toEqual({
      daten: { termin_offen: true, wochen_stunden: 2.5, erinnerung_wochen: 2 },
    });
  });
  it('verlangt Stunden pro Woche und kennt kein Keine', () => {
    expect(terminZuruecknehmen(fd({}))).toHaveProperty('fehler');
    expect(terminZuruecknehmen(fd({ wochen_stunden: '0' }))).toHaveProperty('fehler');
    expect(terminZuruecknehmen(fd({ wochen_stunden: '2', erinnerung_wochen: '0' }))).toHaveProperty('fehler');
  });
});
