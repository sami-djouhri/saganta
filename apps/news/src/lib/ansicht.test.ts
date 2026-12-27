import { describe, expect, it } from 'vitest';
import {
  adresse,
  engineAbfrage,
  filterAus,
  reiter,
  storyZustand,
  zustandsZiel,
  type LeserArtikel,
  type LeserStory,
} from './ansicht';

const THEMEN = ['allgemein', 'politik', 'lokal', 'sport'];

function artikel(teil: Partial<LeserArtikel> = {}): LeserArtikel {
  return {
    id: 1, titel: 't', quelle: 'q', url: 'https://example.invalid/a', kurztext: null,
    erschienen: null, story_id: null, themen: ['allgemein'], wohnort: null, rang: 1,
    warum: [], gelesen: false, gemerkt: false, daumen: 0, ...teil,
  };
}

function story(teil: Partial<LeserStory> = {}): LeserStory {
  return {
    story_id: 7, titel: 's', kurztext: null, themen: ['allgemein'], wohnort: null,
    quellen_zahl: 1, rang: 1, warum: [], gelesen: false, artikel: [artikel()], ...teil,
  };
}

describe('filterAus', () => {
  it('Vorgabe ist Stories ohne Thema', () => {
    expect(filterAus(new URLSearchParams(''), THEMEN)).toEqual({
      ansicht: 'stories', thema: '', gemerkt: false, ungelesen: false,
    });
  });

  it('gemerkt schaltet auf Artikel, weil die Engine gemerkt nur je Artikel kennt', () => {
    expect(filterAus(new URLSearchParams('gemerkt=1'), THEMEN).ansicht).toBe('artikel');
  });

  it('unbekanntes Thema fällt weg statt 422', () => {
    expect(filterAus(new URLSearchParams('thema=quatsch'), THEMEN).thema).toBe('');
    expect(filterAus(new URLSearchParams('thema=lokal'), THEMEN).thema).toBe('lokal');
  });
});

describe('adresse', () => {
  const f = filterAus(new URLSearchParams(''), THEMEN);

  it('Vorgaben stehen nicht in der Adresse', () => {
    expect(adresse(f)).toBe('/');
  });

  it('Thema und Ansicht wandern mit', () => {
    expect(adresse(f, { ansicht: 'artikel', thema: 'lokal' })).toBe('/?ansicht=artikel&thema=lokal');
  });

  it('gemerkt ersetzt ansicht=artikel', () => {
    expect(adresse(f, { ansicht: 'artikel', gemerkt: true })).toBe('/?gemerkt=1');
  });

  it('Rundreise: Adresse und Filter stimmen überein', () => {
    const g = { ansicht: 'artikel' as const, thema: 'politik', gemerkt: false, ungelesen: true };
    const zurueck = filterAus(new URL(`http://x${adresse(g)}`).searchParams, THEMEN);
    expect(zurueck).toEqual(g);
  });
});

describe('engineAbfrage', () => {
  it('Stories mit Thema und ungelesen', () => {
    expect(engineAbfrage({ ansicht: 'stories', thema: 'lokal', gemerkt: false, ungelesen: true }))
      .toBe('/api/leser/stories?thema=lokal&nur_ungelesen=true&limit=40');
  });

  it('gemerkt geht nur an den Artikel-Endpunkt', () => {
    expect(engineAbfrage({ ansicht: 'artikel', thema: '', gemerkt: true, ungelesen: false }))
      .toBe('/api/leser/artikel?nur_gemerkt=true&limit=60');
  });
});

describe('reiter', () => {
  const profil = {
    themen: {
      allgemein: { app: true, briefing: true },
      sport: { app: false, briefing: false },
    },
    themen_namen: { allgemein: 'Allgemein', sport: 'Sport' },
  };

  it('nur Themen, die in der App an sind', () => {
    expect(reiter(profil, '')).toEqual([{ id: 'allgemein', name: 'Allgemein' }]);
  });

  it('das gewählte Thema bleibt sichtbar, auch wenn es aus ist', () => {
    expect(reiter(profil, 'sport').map((r) => r.id)).toEqual(['allgemein', 'sport']);
  });

  it('ohne Profil keine Reiter', () => {
    expect(reiter(null, '')).toEqual([]);
  });
});

describe('storyZustand', () => {
  it('gemerkt, sobald ein Artikel gemerkt ist; Daumen ist der gesetzte', () => {
    const s = story({ artikel: [artikel({ id: 1 }), artikel({ id: 2, gemerkt: true, daumen: -1 })] });
    expect(storyZustand(s)).toEqual({ gemerkt: true, daumen: -1 });
  });

  it('nichts gesetzt', () => {
    expect(storyZustand(story())).toEqual({ gemerkt: false, daumen: 0 });
  });
});

describe('zustandsZiel', () => {
  it('Story mit id geht an den Story-Endpunkt', () => {
    expect(zustandsZiel(story({ story_id: 7 }))).toEqual({ art: 'stories', id: 7 });
  });

  it('Einzelartikel ohne Story geht an den Artikel-Endpunkt', () => {
    expect(zustandsZiel(story({ story_id: null, artikel: [artikel({ id: 42 })] })))
      .toEqual({ art: 'artikel', id: 42 });
  });

  it('leere Karte hat kein Ziel', () => {
    expect(zustandsZiel(story({ story_id: null, artikel: [] }))).toBeNull();
  });
});
