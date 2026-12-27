import { describe, expect, it } from 'vitest';
import { freieQuellen, minutenText, quelleText, quellenFuer, wahlLesen, wahlWert, type GeseheneQuelle } from './quellen';

function q(teil: Partial<GeseheneQuelle>): GeseheneQuelle {
  return { dienst: 'laptop', kennung: '', minuten: 0, zuletzt: '2026-12-20', habit_id: null, habit_name: null, quelle_id: null, verwaltet: '', ...teil };
}

describe('Messquellen', () => {
  const alle = [
    q({ kennung: 'Minecraft', minuten: 45, habit_id: 'h1', quelle_id: 'q1' }),
    q({ kennung: 'Factorio', minuten: 90, habit_id: 'h1', quelle_id: 'q2' }),
    q({ kennung: 'Tetris', minuten: 10 }),
    q({ dienst: 'handy', kennung: 'org.example.app', minuten: 5, verwaltet: 'app' }),
    q({ dienst: 'timer', kennung: 'h2', minuten: 30, verwaltet: 'kalender' }),
    q({ dienst: 'schach', minuten: 20, habit_id: 'h3', quelle_id: 'q3' }),
  ];

  it('an einer Gewohnheit: die meisten Minuten zuerst', () => {
    expect(quellenFuer(alle, 'h1').map((x) => x.kennung)).toEqual(['Factorio', 'Minecraft']);
  });

  it('frei sind nur unzugeordnete, die das Web pflegen darf', () => {
    expect(freieQuellen(alle).map(quelleText)).toEqual(['laptop · Tetris']);
  });

  it('Auswahlwert übersteht Schrägstrich und Umlaute in der Kennung', () => {
    const wert = wahlWert({ dienst: 'laptop', kennung: 'Spiel/Teil 2 – Übung' });
    expect(wahlLesen(wert)).toEqual({ dienst: 'laptop', kennung: 'Spiel/Teil 2 – Übung' });
    expect(wahlLesen(wahlWert({ dienst: 'schach', kennung: '' }))).toEqual({ dienst: 'schach', kennung: '' });
  });

  it('unlesbare Auswahl wird abgelehnt', () => {
    expect(wahlLesen('nur-ein-teil')).toBeNull();
    expect(wahlLesen('/x')).toBeNull();
    expect(wahlLesen('%E0%A4%A/x')).toBeNull();
    expect(wahlLesen(`${'d'.repeat(31)}/x`)).toBeNull();
  });

  it('Minuten lesbar', () => {
    expect(minutenText(45)).toBe('45 min');
    expect(minutenText(90)).toBe('1,5 h');
  });
});
