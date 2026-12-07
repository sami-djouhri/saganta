import { describe, expect, it } from 'vitest';
import {
  GESPERRT_TITEL,
  ausschnittAus,
  mitKlartext,
  netzErgaenzen,
  passtZuTags,
  passtZurSuche,
  tagsNormalisieren,
  textVerweise,
} from './anzeige';

const k = { titel: 'Grüne Ölfarbe', inhalt: '# Kopf\n- Punkt mit [[Malerei]] und `[[kein]]`', tags: ['haus', 'farbe'] };

describe('mitKlartext', () => {
  it('setzt Titel, Ausschnitt und Tags einer offenen privaten Notiz ein', () => {
    const n = mitKlartext({ id: 1, privat: true, chiffre: 'c', titel: '', ausschnitt: '', tags: [] }, { c: k });
    expect(n).toMatchObject({ titel: k.titel, tags: k.tags, gesperrt: false });
    expect(n.ausschnitt).toBe('Kopf Punkt mit [[Malerei]] und [[kein]]');
  });

  it('gesperrt: fester Platzhalter, keine Tags', () => {
    const n = mitKlartext({ id: 1, privat: true, chiffre: 'c', titel: '', tags: ['x'] }, {});
    expect(n).toMatchObject({ titel: GESPERRT_TITEL, tags: [], gesperrt: true });
  });

  it('offene Notizen bleiben, wie sie sind', () => {
    expect(mitKlartext({ id: 1, titel: 'T', tags: ['a'] }, {})).toMatchObject({ titel: 'T', gesperrt: false });
  });
});

describe('Suche und Tags im Browser', () => {
  it('jedes Wort muss vorkommen, ohne Groß/klein und Akzente', () => {
    expect(passtZurSuche(k, 'olfarbe grun')).toBe(true);
    expect(passtZurSuche(k, 'olfarbe blau')).toBe(false);
    expect(passtZurSuche(k, 'HAUS')).toBe(true);
  });
  it('alle Tags müssen gesetzt sein, ganze Tags', () => {
    expect(passtZuTags(k, ['haus'])).toBe(true);
    expect(passtZuTags(k, ['hau'])).toBe(false);
  });
});

describe('Verweise und Netz', () => {
  it('[[ ]] ohne Code, jeder Titel einmal', () => {
    expect(textVerweise('[[A]] [[a]] `[[B]]` ```\n[[C]]\n``` [[D|Anzeige]]')).toEqual(['A', 'D']);
  });

  it('ergänzt Kanten privater Notizen und zählt neu', () => {
    const netz = {
      knoten: [
        { id: 1, titel: '', privat: true, grad: 0, offene_verweise: 0 },
        { id: 2, titel: 'Malerei', grad: 0, offene_verweise: 0 },
      ],
      kanten: [] as { a: number; b: number; art: 'verbunden' | 'text' }[],
      offene: [] as { von: number; titel: string }[],
    };
    const aus = netzErgaenzen(netz, [{ id: 1, titel: 'Privat', inhalt: '[[Malerei]] [[Fehlt]]', tags: ['garten'] }], (t) =>
      t === 'Malerei' ? 2 : null,
    );
    expect(aus.kanten).toEqual([{ a: 1, b: 2, art: 'text' }]);
    expect(aus.knoten[0]).toMatchObject({ titel: 'Privat', grad: 1, offene_verweise: 1, tags: ['garten'] });
    // Die fehlende Notiz wird im Netz ein blasser Knoten, auch von einer privaten aus.
    expect(aus.offene).toEqual([{ von: 1, titel: 'Fehlt' }]);
    expect(aus.knoten[1]).toMatchObject({ grad: 1 });
  });
});

describe('Kleinkram wie im Dienst', () => {
  it('Tags wie tags_normalisieren', () => {
    expect(tagsNormalisieren([' Haus ', 'haus', 'zwei worte', ''])).toEqual(['haus', 'zwei-worte']);
  });
  it('Ausschnitt höchstens 180 Zeichen', () => {
    expect(ausschnittAus('x'.repeat(300))).toHaveLength(180);
  });
});
