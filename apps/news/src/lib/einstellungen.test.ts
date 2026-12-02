import { describe, expect, it } from 'vitest';
import {
  gewichteListe,
  kategorien,
  neueQuelleAus,
  profilPatchAus,
  quelleAenderungAus,
  quellenOrdnen,
  type Quelle,
} from './einstellungen';

function formular(werte: Record<string, string>) {
  const f = new FormData();
  for (const [k, v] of Object.entries(werte)) f.set(k, v);
  return f;
}

describe('profilPatchAus', () => {
  it('setzt jedes Thema ausdrücklich, auch die abgeschalteten', () => {
    const r = profilPatchAus(formular({ 'app:politik': 'on', briefing_minuten: '3' }), ['politik', 'sport']);
    expect('patch' in r && r.patch.themen).toEqual({
      politik: { app: true, briefing: false },
      sport: { app: false, briefing: false },
    });
  });

  it('leere Uhrzeit heißt an dem Tagestyp kein Briefing (null), gesetzte bleibt', () => {
    const r = profilPatchAus(formular({ briefing_minuten: '5', 'zeit:Arbeit': '06:30' }), []);
    expect('patch' in r && r.patch.briefing_zeiten).toEqual({
      Arbeit: '06:30', Schule: null, Urlaub: null, Feiertag: null, Wochenende: null,
    });
  });

  it('im Haushalt nur mit gesetztem Kästchen', () => {
    const an = profilPatchAus(formular({ briefing_minuten: '3', im_haushalt: 'on' }), []);
    const aus = profilPatchAus(formular({ briefing_minuten: '3' }), []);
    expect('patch' in an && an.patch.im_haushalt).toBe(true);
    expect('patch' in aus && aus.patch.im_haushalt).toBe(false);
  });

  it('lehnt Minuten außerhalb 1..15 und krumme Uhrzeiten ab', () => {
    expect(profilPatchAus(formular({ briefing_minuten: '0' }), [])).toHaveProperty('fehler');
    expect(profilPatchAus(formular({ briefing_minuten: '16' }), [])).toHaveProperty('fehler');
    expect(profilPatchAus(formular({ briefing_minuten: '2.5' }), [])).toHaveProperty('fehler');
    expect(profilPatchAus(formular({ briefing_minuten: '3', 'zeit:Schule': '24:00' }), [])).toHaveProperty('fehler');
    expect(profilPatchAus(formular({ briefing_minuten: '3', 'zeit:Schule': '7:00' }), [])).toHaveProperty('fehler');
  });
});

describe('gewichteListe', () => {
  it('übersetzt Themen, behält Quellen, lässt Nullen weg, stärkste zuerst', () => {
    const liste = gewichteListe(
      { 'thema:politik': 0.15, 'quelle:heise': -0.5, 'thema:sport': 0, 'quelle:': 0.3 },
      { politik: 'Politik' },
    );
    expect(liste).toEqual([
      { art: 'quelle', name: 'heise', wert: -0.5 },
      { art: 'thema', name: 'Politik', wert: 0.15 },
    ]);
  });
});

function quelle(teil: Partial<Quelle>): Quelle {
  return {
    id: 1, name: 'a', url: 'https://example.invalid/rss', feed_type: 'rss', category: null,
    weight: 5, is_local: false, is_active: true, max_age_hours: null, article_count: 1,
    latest_fetched_at: null, days_since_latest: 0, status: 'ok', ...teil,
  };
}

describe('Quellen', () => {
  it('verstummte und leere zuerst, abgeschaltete zuletzt', () => {
    const r = quellenOrdnen([
      quelle({ name: 'b', status: 'inactive' }),
      quelle({ name: 'c', status: 'ok' }),
      quelle({ name: 'd', status: 'empty' }),
      quelle({ name: 'e', status: 'stale' }),
      quelle({ name: 'a', status: 'ok' }),
    ]);
    expect(r.map((q) => q.name)).toEqual(['e', 'd', 'a', 'c', 'b']);
  });

  it('Kategorien einmalig und sortiert', () => {
    expect(kategorien([quelle({ category: 'tech' }), quelle({ category: null }), quelle({ category: 'ai' }), quelle({ category: 'tech' })]))
      .toEqual(['ai', 'tech']);
  });

  it('neue Quelle verlangt Name und http(s)-Adresse, nur drei Arten', () => {
    const gut = neueQuelleAus(formular({ name: ' Probe ', url: 'https://example.invalid/feed', feed_type: 'rss', weight: '6' }));
    expect(gut).toEqual({
      rumpf: { name: 'Probe', url: 'https://example.invalid/feed', feed_type: 'rss', category: null, weight: 6, is_local: false, is_active: true },
    });
    expect(neueQuelleAus(formular({ name: '', url: 'https://example.invalid/' }))).toHaveProperty('fehler');
    expect(neueQuelleAus(formular({ name: 'x', url: 'javascript:alert(1)' }))).toHaveProperty('fehler');
    expect(neueQuelleAus(formular({ name: 'x', url: 'https://example.invalid/', feed_type: 'newsletter' }))).toHaveProperty('fehler');
  });

  it('Änderung trägt nur Schalter und Gewicht, nie Name oder Adresse', () => {
    const r = quelleAenderungAus(formular({ id: '4', is_active: 'false', name: 'neu', url: 'https://example.invalid/' }));
    expect(r).toEqual({ id: 4, rumpf: { is_active: false } });
    expect(quelleAenderungAus(formular({ id: '4', weight: '11' }))).toHaveProperty('fehler');
    expect(quelleAenderungAus(formular({ id: '4' }))).toHaveProperty('fehler');
    expect(quelleAenderungAus(formular({ id: 'x', weight: '3' }))).toHaveProperty('fehler');
  });
});
