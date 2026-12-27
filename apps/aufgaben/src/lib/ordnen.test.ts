import { describe, expect, it } from 'vitest';
import type { Aufgabe } from './aufgaben-bff';
import {
  turnusEtikett,
  dauer,
  datumsEtikett,
  demnaechst,
  gehoertZuHeute,
  istFaellig,
  istHeuteGeplant,
  istOffen,
  istUeberfaellig,
  nachDringlichkeit,
  nachProjekt,
  nachTagesablauf,
  pool,
  projekteAus,
  nameAusSlug,
  liegtSeit,
  alterEtikett,
  tagePlus,
  tagesGruppen,
  tagesLast,
  unterFortschritt,
  unteraufgabenNach,
} from './ordnen';

const HEUTE = '2026-09-13';

function a(teil: Partial<Aufgabe> & { id: string }): Aufgabe {
  return {
    title: teil.id,
    priority: 'mittel',
    completed: false,
    ...teil,
  } as Aufgabe;
}

describe('istOffen', () => {
  it('hoert auf beide Quellen', () => {
    expect(istOffen(a({ id: '1' }))).toBe(true);
    expect(istOffen(a({ id: '2', completed: true }))).toBe(false);
    expect(istOffen(a({ id: '3', status: 'done' }))).toBe(false);
    // Abgebrochen ist nicht offen. Ohne diesen Zweig taucht jede stillgelegte
    // Aufgabe wieder in der Tagesliste auf.
    expect(istOffen(a({ id: '4', status: 'cancelled' }))).toBe(false);
  });
});

describe('Faelligkeit', () => {
  it('ohne Datum ist nichts faellig', () => {
    // Der Pool ist kein Mahnstapel.
    expect(istFaellig(a({ id: '1' }), HEUTE)).toBe(false);
    expect(istUeberfaellig(a({ id: '1' }), HEUTE)).toBe(false);
  });

  it('trennt heute von ueberfaellig', () => {
    expect(istFaellig(a({ id: '1', due_date: HEUTE }), HEUTE)).toBe(true);
    expect(istUeberfaellig(a({ id: '1', due_date: HEUTE }), HEUTE)).toBe(false);
    expect(istUeberfaellig(a({ id: '2', due_date: '2026-09-12' }), HEUTE)).toBe(true);
  });
});

describe('istHeuteGeplant', () => {
  it('erkennt Plantag und Zeitfenster', () => {
    expect(istHeuteGeplant(a({ id: '1', planned_date: HEUTE }), HEUTE)).toBe(true);
    expect(
      istHeuteGeplant(a({ id: '2', scheduled_start: `${HEUTE}T09:00:00` }), HEUTE),
    ).toBe(true);
    expect(
      istHeuteGeplant(a({ id: '3', scheduled_start: '2026-09-14T09:00:00' }), HEUTE),
    ).toBe(false);
  });
});

describe('gehoertZuHeute', () => {
  it('nimmt faellig, geplant und Tagesziel, sonst nichts', () => {
    expect(gehoertZuHeute(a({ id: '1', due_date: HEUTE }), HEUTE)).toBe(true);
    expect(gehoertZuHeute(a({ id: '2', planned_date: HEUTE }), HEUTE)).toBe(true);
    expect(gehoertZuHeute(a({ id: '3', goal_id: 'z1' }), HEUTE)).toBe(true);
    expect(gehoertZuHeute(a({ id: '4' }), HEUTE)).toBe(false);
    // Erledigtes gehoert nie zu heute, auch wenn es heute faellig war.
    expect(gehoertZuHeute(a({ id: '5', due_date: HEUTE, completed: true }), HEUTE)).toBe(false);
  });
});

describe('nachTagesablauf', () => {
  it('stellt Zeitgebundenes nach Uhrzeit voran', () => {
    const liste = [
      a({ id: 'ohne', priority: 'dringend' }),
      a({ id: 'spaet', scheduled_start: `${HEUTE}T16:00:00` }),
      a({ id: 'frueh', scheduled_start: `${HEUTE}T08:00:00` }),
    ];
    expect(liste.sort(nachTagesablauf(HEUTE)).map((x) => x.id)).toEqual([
      'frueh',
      'spaet',
      'ohne',
    ]);
  });

  it('liest auch due_time als Uhrzeit', () => {
    const liste = [
      a({ id: 'b', due_date: HEUTE, due_time: '14:00' }),
      a({ id: 'a', due_date: HEUTE, due_time: '09:30' }),
    ];
    expect(liste.sort(nachTagesablauf(HEUTE)).map((x) => x.id)).toEqual(['a', 'b']);
  });

  it('ignoriert ein Zeitfenster eines anderen Tages', () => {
    // Sonst zoege die Aufgabe von uebermorgen die heutige Liste an sich.
    const liste = [
      a({ id: 'morgen', scheduled_start: '2026-09-14T06:00:00' }),
      a({ id: 'heute', scheduled_start: `${HEUTE}T20:00:00` }),
    ];
    expect(liste.sort(nachTagesablauf(HEUTE))[0]!.id).toBe('heute');
  });
});

describe('nachDringlichkeit', () => {
  it('Prioritaet vor Datum vor Titel', () => {
    const liste = [
      a({ id: 'c', priority: 'mittel', title: 'Beta' }),
      a({ id: 'b', priority: 'mittel', title: 'Alpha' }),
      a({ id: 'a', priority: 'dringend' }),
    ];
    expect(liste.sort(nachDringlichkeit).map((x) => x.id)).toEqual(['a', 'b', 'c']);
  });

  it('stellt Undatiertes hinter Datiertes', () => {
    const liste = [a({ id: 'ohne' }), a({ id: 'mit', due_date: '2027-01-01' })];
    expect(liste.sort(nachDringlichkeit).map((x) => x.id)).toEqual(['mit', 'ohne']);
  });
});

describe('tagesGruppen', () => {
  const alle = [
    a({ id: 'alt', due_date: '2026-09-01' }),
    a({ id: 'heute', due_date: HEUTE }),
    a({ id: 'geplant', planned_date: HEUTE }),
    a({ id: 'ziel', goal_id: 'z1' }),
    a({ id: 'pool' }),
    a({ id: 'fertig', due_date: HEUTE, completed: true }),
  ];

  it('ordnet in die vier Gruppen', () => {
    const g = tagesGruppen(alle, HEUTE);
    expect(g.map((x) => x.schluessel)).toEqual(['ueberfaellig', 'heute', 'geplant', 'ziel']);
    expect(g[0]!.aufgaben.map((x) => x.id)).toEqual(['alt']);
    expect(g[1]!.aufgaben.map((x) => x.id)).toEqual(['heute']);
  });

  it('nennt keine Aufgabe zweimal', () => {
    // Eine Aufgabe, die heute faellig UND heute geplant ist UND an einem Ziel
    // haengt, stand in der ersten Fassung dreimal da.
    const doppelt = [a({ id: 'x', due_date: HEUTE, planned_date: HEUTE, goal_id: 'z1' })];
    const ids = tagesGruppen(doppelt, HEUTE).flatMap((g) => g.aufgaben.map((x) => x.id));
    expect(ids).toEqual(['x']);
  });

  it('nennt eine ueberfaellige, eingeplante Aufgabe nur unter Ueberfaellig', () => {
    const beides = [a({ id: 'x', due_date: '2026-09-01', planned_date: HEUTE })];
    const g = tagesGruppen(beides, HEUTE);
    expect(g.map((x) => x.schluessel)).toEqual(['ueberfaellig']);
    expect(g.flatMap((x) => x.aufgaben.map((y) => y.id))).toEqual(['x']);
  });

  it('laesst leere Gruppen weg', () => {
    expect(tagesGruppen([a({ id: 'pool' })], HEUTE)).toEqual([]);
  });

  it('zeigt Erledigtes nicht', () => {
    const ids = tagesGruppen(alle, HEUTE).flatMap((g) => g.aufgaben.map((x) => x.id));
    expect(ids).not.toContain('fertig');
  });
});

describe('pool', () => {
  it('ist das Undatierte und Ungeplante', () => {
    const alle = [
      a({ id: 'pool' }),
      a({ id: 'datiert', due_date: '2026-10-01' }),
      a({ id: 'geplant', planned_date: HEUTE }),
      a({ id: 'fertig', completed: true }),
    ];
    expect(pool(alle, HEUTE).map((x) => x.id)).toEqual(['pool']);
  });
});

describe('demnaechst', () => {
  it('nimmt das Fenster nach heute bis zur Grenze', () => {
    const alle = [
      a({ id: 'heute', due_date: HEUTE }),
      a({ id: 'morgen', due_date: '2026-09-14' }),
      a({ id: 'in7', due_date: '2026-09-20' }),
      a({ id: 'in8', due_date: '2026-09-21' }),
    ];
    expect(demnaechst(alle, HEUTE).map((x) => x.id)).toEqual(['morgen', 'in7']);
  });

  it('zeigt auch Eingeplantes ohne Frist, aber nichts, was schon auf Heute steht', () => {
    const alle = [
      a({ id: 'plan-morgen', planned_date: '2026-09-14' }),
      a({ id: 'plan-in8', planned_date: '2026-09-21' }),
      a({ id: 'heute-geplant-frist-spaeter', planned_date: HEUTE, due_date: '2026-09-15' }),
    ];
    expect(demnaechst(alle, HEUTE).map((x) => x.id)).toEqual(['plan-morgen']);
  });
});

describe('tagesLast', () => {
  it('summiert die Dauer der Heute-Liste und nennt, was keine hat', () => {
    const alle = [
      a({ id: 'f', due_date: HEUTE, estimated_minutes: 30 }),
      a({ id: 'g', planned_date: HEUTE, estimated_minutes: 45 }),
      a({ id: 'ohne', planned_date: HEUTE }),
      a({ id: 'spaeter', planned_date: '2026-09-20', estimated_minutes: 600 }),
      a({ id: 'erledigt', due_date: HEUTE, estimated_minutes: 90, completed: true }),
    ];
    expect(tagesLast(alle, HEUTE)).toEqual({ minuten: 75, ohneDauer: 1 });
  });
});

describe('liegtSeit', () => {
  it('zaehlt Tage ab dem Anlagedatum, auch ueber die Zeitumstellung', () => {
    expect(liegtSeit('2026-11-05T15:06:00.123+00:00', '2026-12-12')).toBe(37);
    expect(liegtSeit('2026-10-20T23:30:00', '2026-10-27')).toBe(7);
    expect(liegtSeit('2026-12-12T08:00:00', '2026-12-12')).toBe(0);
  });

  it('ohne Anlagedatum null', () => {
    expect(liegtSeit(null, '2026-12-12')).toBeNull();
    expect(liegtSeit(undefined, '2026-12-12')).toBeNull();
  });
});

// Dieselben Faelle wie AlterTest.kt in der App.
describe('alterEtikett', () => {
  it('neutral bis 30 Tage, mit Datum im Titel', () => {
    expect(alterEtikett('2026-12-25T08:00:00+00:00', '2026-12-25')).toEqual({ text: 'angelegt heute', warnung: false, titel: 'angelegt am 25.12.2026' });
    expect(alterEtikett('2026-12-24T08:00:00', '2026-12-25')?.text).toBe('angelegt gestern');
    expect(alterEtikett('2026-11-25T08:00:00', '2026-12-25')?.text).toBe('angelegt vor 30 Tagen');
  });

  it('ab 31 Tagen der Hinweis liegt seit, ausser beim Wartenden', () => {
    const alt = alterEtikett('2026-11-05T15:06:00.123+00:00', '2026-12-25');
    expect(alt?.text).toBe('liegt seit 50 Tagen');
    expect(alt?.warnung).toBe(true);
    expect(alt?.titel.startsWith('angelegt am 05.11.2026')).toBe(true);
    expect(alterEtikett('2026-11-05T15:06:00', '2026-12-25', false)).toEqual({ text: 'angelegt vor 50 Tagen', warnung: false, titel: 'angelegt am 05.11.2026' });
  });

  it('ohne Anlagedatum null', () => {
    expect(alterEtikett(null, '2026-12-25')).toBeNull();
    expect(alterEtikett('', '2026-12-25')).toBeNull();
  });
});

describe('tagePlus', () => {
  it('rechnet ueber Monats- und Jahresgrenzen', () => {
    expect(tagePlus('2026-09-30', 1)).toBe('2026-10-01');
    expect(tagePlus('2026-12-31', 1)).toBe('2027-01-01');
    expect(tagePlus('2026-01-01', -1)).toBe('2025-12-31');
  });

  it('ueberspringt die Zeitumstellung nicht', () => {
    expect(tagePlus('2026-03-28', 1)).toBe('2026-03-29');
    expect(tagePlus('2026-03-29', 1)).toBe('2026-03-30');
    expect(tagePlus('2026-10-24', 1)).toBe('2026-10-25');
    expect(tagePlus('2026-10-25', 1)).toBe('2026-10-26');
  });

  it('kennt den Schaltjahrestag', () => {
    expect(tagePlus('2028-02-28', 1)).toBe('2028-02-29');
    expect(tagePlus('2026-02-28', 1)).toBe('2026-03-01');
  });
});

describe('nachProjekt', () => {
  it('gruppiert und stellt Projektloses ans Ende', () => {
    const alle = [
      a({ id: 'ohne' }),
      a({ id: 'p1', project_id: 'b' }),
      a({ id: 'p2', project_id: 'a' }),
    ];
    const g = nachProjekt(alle, [
      { id: 'a', name: 'Anbau' },
      { id: 'b', name: 'Balkon' },
    ]);
    expect(g.map((x) => x.titel)).toEqual(['Anbau', 'Balkon', 'Ohne Projekt']);
  });

  it('benennt ein unbekanntes Projekt, statt es zu verschlucken', () => {
    const g = nachProjekt([a({ id: 'x', project_id: 'weg' })], []);
    expect(g[0]!.titel).toBe('Unbekanntes Projekt');
  });
});

describe('dauer', () => {
  it('schreibt Minuten und Stunden mit Komma', () => {
    expect(dauer(45)).toBe('45 min');
    expect(dauer(90)).toBe('1,5 h');
    expect(dauer(120)).toBe('2 h');
    expect(dauer(null)).toBe('');
    expect(dauer(0)).toBe('');
  });
});

describe('datumsEtikett', () => {
  it('benennt die drei nahen Tage', () => {
    expect(datumsEtikett(HEUTE, HEUTE)).toBe('Heute');
    expect(datumsEtikett('2026-09-14', HEUTE)).toBe('Morgen');
    expect(datumsEtikett('2026-09-12', HEUTE)).toBe('Gestern');
  });

  it('schreibt sonst Wochentag und Datum', () => {
    expect(datumsEtikett('2026-09-20', HEUTE)).toBe('So, 20.09.');
  });
});

describe('angeheftete Tage (seit dem Aufgaben-Dienst)', () => {
  const heute = '2026-11-03';
  it('gestern geheftet und offen steht heute', () => {
    expect(istHeuteGeplant(a({ id: 'g', planned_date: '2026-11-02' }), heute)).toBe(true);
  });
  it('an einen spaeteren Tag geheftet ist kein Vorrat', () => {
    expect(pool([a({ id: 'm', planned_date: '2026-11-10' })], heute)).toEqual([]);
  });
});

describe('Projektaufgaben auf der Startseite (ZIELBILD 108)', () => {
  const heute = '2026-11-12';
  it('stehen nicht im Vorrat und nicht im Ausblick', () => {
    const alle = [
      a({ id: 'eigen' }),
      a({ id: 'proj', project_id: 'lager' }),
      a({ id: 'proj-bald', project_id: 'lager', due_date: '2026-11-14' }),
      a({ id: 'eigen-bald', due_date: '2026-11-14' }),
    ];
    expect(pool(alle, heute).map((x) => x.id)).toEqual(['eigen']);
    expect(demnaechst(alle, heute).map((x) => x.id)).toEqual(['eigen-bald']);
  });

  it('kommen auf Heute, wenn faellig oder eingeplant', () => {
    const alle = [
      a({ id: 'proj', project_id: 'lager' }),
      a({ id: 'proj-faellig', project_id: 'lager', due_date: heute }),
      a({ id: 'proj-geplant', project_id: 'lager', planned_date: heute }),
    ];
    const ids = tagesGruppen(alle, heute).flatMap((g) => g.aufgaben.map((x) => x.id));
    expect(ids.sort()).toEqual(['proj-faellig', 'proj-geplant']);
  });
});

describe('projekteAus', () => {
  it('nimmt Namen aus dem ProjectDeck und ergaenzt fehlende Slugs', () => {
    const p = projekteAus(
      [a({ id: '1', project_id: 'saganta-lager' }), a({ id: '2', project_id: 'karten' })],
      [
        { slug: 'karten', name: 'Karten', status: 'active' },
        { slug: 'alt', name: 'Alt', status: 'archived' },
        { slug: 'medien', name: 'Medien', status: 'active' },
      ],
    );
    expect(p.map((x) => [x.id, x.name])).toEqual([
      ['karten', 'Karten'],
      ['medien', 'Medien'],
      ['saganta-lager', 'Saganta Lager'],
    ]);
  });

  it('macht aus einem Slug einen lesbaren Namen', () => {
    expect(nameAusSlug('djouhri-de')).toBe('Djouhri De');
  });
});

describe('Unteraufgaben', () => {
  it('zaehlt den Fortschritt, ohne Liste null', () => {
    expect(unterFortschritt(a({ id: 'x' }))).toBeNull();
    expect(unterFortschritt(a({ id: 'y', unteraufgaben: [] }))).toBeNull();
    expect(
      unterFortschritt(
        a({ id: 'z', unteraufgaben: [{ text: 'a', erledigt: true }, { text: 'b', erledigt: false }] }),
      ),
    ).toEqual({ erledigt: 1, gesamt: 2 });
  });

  it('legt an, schaltet um, entfernt; leer wird null', () => {
    const eins = unteraufgabenNach(null, { art: 'anlegen', text: '  Reifen  ' });
    expect(eins).toEqual([{ text: 'Reifen', erledigt: false }]);
    expect(unteraufgabenNach(null, { art: 'anlegen', text: '   ' })).toBeNull();
    const um = unteraufgabenNach(eins, { art: 'umschalten', index: 0 });
    expect(um?.[0]?.erledigt).toBe(true);
    expect(unteraufgabenNach(um, { art: 'umschalten', index: 7 })).toEqual(um);
    expect(unteraufgabenNach(um, { art: 'entfernen', index: 0 })).toBeNull();
  });
});

describe('turnusEtikett', () => {
  it('nennt die gaengigen Abstaende als Wort, sonst die Tage', () => {
    expect(turnusEtikett(7)).toBe('wöchentlich');
    expect(turnusEtikett(30)).toBe('monatlich');
    expect(turnusEtikett(14)).toBe('alle 14 T');
    expect(turnusEtikett(null)).toBe('');
  });
});
