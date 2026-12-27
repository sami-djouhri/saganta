/**
 * Dieselben Fälle wie `DublettenVCardTest` in der App (saganta-apps
 * feature-kontakte): Web und App sollen dieselben Paare finden und dasselbe
 * Ergebnis bauen. Wer hier einen Fall ändert, ändert ihn dort mit.
 */
import { describe, expect, it } from 'vitest';
import { alsFormular, finden, paarSchluessel, rufnummerVergleichbar, verschiedenLaden, verschiedenMerken, zusammen, type DublettenKontakt } from './dubletten';
import { lesen, schonDa, schreiben } from './vcard';

function k(teil: Partial<DublettenKontakt> & { id: string }): DublettenKontakt {
  return {
    name: '', telefon: null, email: null, adresse: null, geburtstag: null, gruppe: null, notiz: null,
    jahrestage: [], termine: [], gesperrt: false, ...teil,
  };
}

describe('Dubletten', () => {
  it('findet nach Nummer, Mail und Name, gesperrte nie', () => {
    const paare = finden([
      k({ id: 'a', name: 'Anna Berg', telefon: '0151 123456' }),
      k({ id: 'b', name: 'A. Berg', telefon: '+49 151 123456' }),
      k({ id: 'c', name: 'berg anna' }),
      k({ id: 'd', name: 'Zora', email: 'z@example.invalid' }),
      k({ id: 'e', name: 'Zora Z', email: ' Z@example.invalid ' }),
      k({ id: 'g', name: 'Verschlüsselt', gesperrt: true }),
    ]).map((p) => [p.a.id, p.b.id, p.grund]);
    // Sichere Paare zuerst, gleicher Name allein danach als Frage.
    expect(paare).toEqual([
      ['a', 'b', 'gleiche Nummer'],
      ['d', 'e', 'gleiche Mail'],
      ['a', 'c', 'gleicher Name: dieselbe Person?'],
    ]);
  });

  it('gleicher Name ist nur eine Frage; Marke und verschiedene Zusätze nehmen sie weg', () => {
    const a = k({ id: 'a', name: 'Anna', zusatz: 'Arbeit' });
    const b = k({ id: 'b', name: 'Anna', zusatz: 'Nachbarin' });
    const c = k({ id: 'c', name: 'Anna' });
    const paare = finden([a, b, c]);
    expect(paare.map((p) => paarSchluessel(p.a.id, p.b.id))).toEqual(['a|c', 'b|c']);
    expect(paare.every((p) => !p.sicher && p.zusatzHilft)).toBe(true);
    expect(finden([a, b, c], new Set(['a|c'])).map((p) => paarSchluessel(p.a.id, p.b.id))).toEqual(['b|c']);
    const nachname = finden([k({ id: 'x', name: 'Anna Berg' }), k({ id: 'y', name: 'Anna Berg' })]);
    expect(nachname[0]!.zusatzHilft).toBe(false);
    // Gleiche Nummer bleibt sicher doppelt, auch mit verschiedenen Zusätzen.
    expect(finden([{ ...a, telefon: '0151 1' }, { ...b, telefon: '0151 1' }])[0]!.sicher).toBe(true);
    expect(zusammen(c, a).entwurf.zusatz).toBe('Arbeit');
    expect(alsFormular(zusammen(c, a).entwurf).get('zusatz')).toBe('Arbeit');
  });

  it('merkt verschiedene Personen nur in der Ablage des Browsers', () => {
    const daten = new Map<string, string>();
    const ablage = { getItem: (s: string) => daten.get(s) ?? null, setItem: (s: string, v: string) => void daten.set(s, v) };
    expect(verschiedenLaden(ablage).size).toBe(0);
    verschiedenMerken(ablage, paarSchluessel('b', 'a'));
    expect([...verschiedenLaden(ablage)]).toEqual(['a|b']);
    expect(verschiedenLaden({ getItem: () => 'kaputt' }).size).toBe(0);
  });

  it('füllt Lücken aus dem zweiten und vereinigt Tage, Termine und Notizen', () => {
    const a = k({ id: 'a', name: 'Anna', telefon: '1', notiz: 'x',
      jahrestage: [{ bezeichnung: 'Hochzeitstag', datum: '2020-06-20' }], termine: [{ ref: 't1', label: '', start: null }] });
    const b = k({ id: 'b', name: 'Anna B', telefon: '2', email: 'm@example.invalid', notiz: 'y',
      jahrestage: [{ bezeichnung: 'hochzeitstag', datum: '2020-06-20' }, { bezeichnung: 'Kennenlernen', datum: '2018-01-01' }],
      termine: [{ ref: 't1', label: '', start: null }, { ref: 't2', label: '', start: null }] });
    const { entwurf, termine } = zusammen(a, b);
    expect(entwurf.name).toBe('Anna');
    expect(entwurf.telefon).toBe('1');
    expect(entwurf.email).toBe('m@example.invalid');
    expect(entwurf.notiz).toBe('x\n\ny');
    expect(entwurf.jahrestage).toHaveLength(2);
    expect(termine.map((t) => t.ref)).toEqual(['t1', 't2']);
  });

  it('vergleicht Rufnummern wie die App', () => {
    expect(rufnummerVergleichbar('+49 151 123')).toBe('49151123');
    expect(rufnummerVergleichbar('0049151123')).toBe('49151123');
    expect(rufnummerVergleichbar('0151 123')).toBe('49151123');
    expect(rufnummerVergleichbar('keine')).toBe('');
  });
});

describe('vCard', () => {
  it('übersteht den Rundlauf, Zeilen höchstens 75 Bytes', () => {
    const anna = k({
      id: 'a', name: 'Anna Maria Berg', telefon: '+49 151 1', email: 'a@example.invalid',
      adresse: 'Musterweg 1, 12345 Erfundenstadt', geburtstag: '1992-02-29', gruppe: 'Familie',
      notiz: 'Zeile; eins,\nZeile zwei ' + 'ä'.repeat(60),
      jahrestage: [{ bezeichnung: 'Hochzeitstag', datum: '2020-06-20' }],
    });
    const text = schreiben([anna, k({ id: 'g', name: 'x', gesperrt: true })]);
    expect(text.split('\r\n').every((z) => new TextEncoder().encode(z).length <= 75)).toBe(true);
    const [e, ...rest] = lesen(text);
    expect(rest).toHaveLength(0);
    expect(e!.name).toBe('Anna Maria Berg');
    expect(e!.telefon).toBe('+49 151 1');
    expect(e!.adresse).toBe('Musterweg 1, 12345 Erfundenstadt');
    expect(e!.geburtstag).toBe('1992-02-29');
    expect(e!.gruppe).toBe('Familie');
    expect(e!.notiz).toBe(anna.notiz);
    expect(e!.jahrestage).toEqual([{ bezeichnung: 'Hochzeitstag', datum: '2020-06-20' }]);
  });

  it('liest eine Datei aus einem anderen Programm', () => {
    const text = [
      'BEGIN:VCARD', 'VERSION:3.0', 'N:Berg;Anna;;;', 'item1.TEL;type=CELL:0151 2',
      'ADR;TYPE=HOME:;;Hauptstr. 5;Erfundenstadt;;12345;Deutschland', 'BDAY:--0612', 'X-ANNIVERSARY:20200620',
      'END:VCARD', 'BEGIN:VCARD', 'VERSION:4.0', 'FN:Ohne', ' Umbruch', 'END:VCARD',
    ].join('\n');
    const l = lesen(text);
    expect(l.map((e) => e.name)).toEqual(['Anna Berg', 'OhneUmbruch']);
    expect(l[0]!.adresse).toBe('Hauptstr. 5, 12345 Erfundenstadt');
    expect(l[0]!.geburtstag).toBeNull();
    expect(l[0]!.jahrestage).toEqual([{ bezeichnung: 'Jahrestag', datum: '2020-06-20' }]);
  });

  it('überspringt beim Einlesen, was mit Name und Nummer schon da ist', () => {
    const bekannt = [{ name: 'Anna Berg', telefon: '0151 2' }];
    const [e] = lesen('BEGIN:VCARD\nFN:anna berg\nTEL:+49 151 2\nEND:VCARD');
    expect(schonDa(bekannt, e!, rufnummerVergleichbar)).toBe(true);
    expect(schonDa(bekannt, { ...e!, telefon: '0151 3' }, rufnummerVergleichbar)).toBe(false);
  });
});
