import { describe, expect, it } from 'vitest';
import { dauerKurz, handyJeTag, istFenster, istJeTag, istSicht, istTitel, spurLage, type IstBlock, type IstStreifen } from './istspur';

const block = (start: string, ende: string, mehr: Partial<IstBlock> = {}): IstBlock => ({
  start, ende, minuten: 0, art: 'handy', quelle: 'handy', ...mehr,
});

describe('Ist-Spur', () => {
  it('teilt an Mitternacht und laesst Tage ausserhalb weg', () => {
    const jeTag = istJeTag(
      [block('2026-12-03T23:30', '2026-12-04T00:20', { titel: 'Videoportal' })],
      ['2026-12-04'],
    );
    expect(jeTag.get('2026-12-03')).toBeUndefined();
    expect(jeTag.get('2026-12-04')?.map((s) => [s.von, s.bis])).toEqual([[0, 20]]);
  });

  it('nennt das Ziel vor der App und markiert es', () => {
    const b = block('2026-12-04T09:00', '2026-12-04T09:20', { titel: 'Sprachkurs', habit_id: 'h1', habit_name: 'Sprachen', art: 'lernen' });
    expect(istTitel(b)).toBe('Sprachen (Sprachkurs)');
    expect(istJeTag([b], ['2026-12-04']).get('2026-12-04')?.[0]?.ziel).toBe(true);
  });

  it('verwirft Unlesbares und Leeres', () => {
    const jeTag = istJeTag(
      [block('kaputt', '2026-12-04T09:20'), block('2026-12-04T10:00', '2026-12-04T10:00')],
      ['2026-12-04'],
    );
    expect(jeTag.size).toBe(0);
  });

  it('legt Handy und Taetigkeit in getrennte Spuren, Handy aussen', () => {
    const tag = istJeTag(
      [
        block('2026-12-04T20:00', '2026-12-04T21:00', { spur: 'handy', anteile: [{ titel: 'Video', art: 'handy', minuten: 40 }] }),
        block('2026-12-04T20:00', '2026-12-04T21:30', { spur: 'taetigkeit', art: 'spiel', quelle: 'laptop' }),
      ],
      ['2026-12-04'],
    ).get('2026-12-04')!;
    const handy = tag.find((s) => s.spur === 'handy')!;
    const spiel = tag.find((s) => s.spur === 'taetigkeit')!;
    expect(spurLage(handy, tag)).toEqual({ index: 0, anzahl: 2 });
    expect(spurLage(spiel, tag)).toEqual({ index: 1, anzahl: 2 });
    expect(handy.detail).toBe('Video 40 min');
  });

  it('nimmt ohne Feld spur die Quelle (alter Dienst)', () => {
    const tag = istJeTag([block('2026-12-04T09:00', '2026-12-04T09:30', { quelle: 'schach' })], ['2026-12-04']).get('2026-12-04')!;
    expect(tag[0]!.spur).toBe('taetigkeit');
    expect(spurLage(tag[0]!, tag)).toEqual({ index: 0, anzahl: 1 });
  });

  it('zählt Handyminuten je Tag, über Mitternacht anteilig, Tätigkeiten nicht', () => {
    const jeTag = handyJeTag(
      [
        block('2026-12-04T09:00', '2026-12-04T10:00', { minuten: 25, spur: 'handy' }),
        block('2026-12-04T23:00', '2026-12-05T01:00', { minuten: 40, spur: 'handy' }),
        block('2026-12-04T12:00', '2026-12-04T13:00', { minuten: 60, quelle: 'schach', spur: 'taetigkeit' }),
      ],
      ['2026-12-04', '2026-12-05'],
    );
    expect(jeTag.get('2026-12-04')).toBe(45);
    expect(jeTag.get('2026-12-05')).toBe(20);
  });

  it('kürzt die Dauer für den Tageskopf', () => {
    expect(dauerKurz(45)).toBe('45 min');
    expect(dauerKurz(120)).toBe('2 h');
    expect(dauerKurz(370)).toBe('6 h 10');
  });
});

describe('Stundenfenster mit Gemessenem', () => {
  const st = (von: number, bis: number): IstStreifen =>
    ({ von, bis, titel: 'x', art: 'handy', minuten: bis - von, ziel: false, spur: 'handy', detail: '' }) as IstStreifen;

  it('ein Stück nach Mitternacht zieht das Raster nicht auf 0 Uhr', () => {
    expect(istFenster(7 * 60, 21 * 60, [st(0, 30)])).toEqual({ startMin: 7 * 60, endMin: 21 * 60 });
  });

  it('früher Morgen zählt bis 5 Uhr, später Abend ganz', () => {
    expect(istFenster(7 * 60, 21 * 60, [st(6 * 60 + 10, 6 * 60 + 40)]).startMin).toBe(6 * 60);
    expect(istFenster(7 * 60, 21 * 60, [st(4 * 60, 5 * 60 + 30)]).startMin).toBe(5 * 60);
    expect(istFenster(7 * 60, 21 * 60, [st(23 * 60 + 20, 24 * 60)]).endMin).toBe(24 * 60);
  });

  it('ein Termin um 3 Uhr bleibt maßgeblich, Gemessenes ändert daran nichts', () => {
    expect(istFenster(3 * 60, 21 * 60, [st(0, 30)]).startMin).toBe(3 * 60);
  });

  it('was vor dem Fenster liegt, wird Marke am oberen Rand, was hineinragt, beschnitten', () => {
    expect(istSicht(st(0, 30), 7 * 60)).toEqual({ von: 7 * 60, bis: 7 * 60, davor: true });
    expect(istSicht(st(6 * 60 + 30, 7 * 60 + 30), 7 * 60)).toEqual({ von: 7 * 60, bis: 7 * 60 + 30, davor: false });
    expect(istSicht(st(9 * 60, 10 * 60), 7 * 60)).toEqual({ von: 9 * 60, bis: 10 * 60, davor: false });
  });
});
