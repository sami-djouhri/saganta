import { describe, expect, it } from 'vitest';
import { alsAntwort, kalenderVorgabe, kartenAufrufe, pruefeFrage, vorkommenAus } from './assistent';

const s = () => 'schluessel-1';
const termin = { calendar_id: 'c1', title: 'Steuer', start: '2026-12-21T14:00:00', end: '2026-12-21T16:00:00', all_day: false };

describe('vorkommenAus', () => {
  it('liest Serie und Datum', () => {
    expect(vorkommenAus('abc::2026-12-21')).toEqual({ serie: 'abc', datum: '2026-12-21' });
    expect(vorkommenAus('abc::2026-12-21T10:00')).toEqual({ serie: 'abc', datum: '2026-12-21' });
    expect(vorkommenAus('abc')).toBeNull();
    expect(vorkommenAus('::2026-12-21')).toBeNull();
    expect(vorkommenAus('abc::morgen')).toBeNull();
  });
});

describe('kartenAufrufe', () => {
  it('termin_anlegen nimmt den Kalender der Karte, sonst die Vorgabe, sonst nichts', () => {
    expect(kartenAufrufe('termin_anlegen', { termin }, 'vorgabe', s)).toEqual([
      { methode: 'POST', pfad: '/api/events', rumpf: { ...termin, anlege_schluessel: 'schluessel-1' } },
    ]);
    const ohne = { ...termin, calendar_id: null };
    expect(kartenAufrufe('termin_anlegen', { termin: ohne }, 'vorgabe', s)?.[0]?.rumpf?.calendar_id).toBe('vorgabe');
    expect(kartenAufrufe('termin_anlegen', { termin: ohne }, null, s)).toBeNull();
    expect(kartenAufrufe('termin_anlegen', { termin: { title: 'x' } }, 'v', s)).toBeNull();
  });

  it('termin_anlegen laesst fremde Felder weg', () => {
    const r = kartenAufrufe('termin_anlegen', { termin: { ...termin, owner_sub: 'x' } }, null, s);
    expect(r?.[0]?.rumpf).not.toHaveProperty('owner_sub');
  });

  it('termin_aendern: Einzeltermin und „alle" aendern am Ort', () => {
    expect(kartenAufrufe('termin_aendern', { termin_id: 'e1', umfang: null, termin }, null, s)).toEqual([
      { methode: 'PUT', pfad: '/api/events/e1', rumpf: termin },
    ]);
    expect(kartenAufrufe('termin_aendern', { termin_id: 'b::2026-12-21', umfang: 'alle', termin }, null, s)?.[0]).toMatchObject({
      methode: 'PUT', pfad: `/api/events/${encodeURIComponent('b::2026-12-21')}`,
    });
  });

  it('termin_aendern: nur dieser = Ausnahme plus Einzeltermin ohne Regel', () => {
    const r = kartenAufrufe('termin_aendern', { termin_id: 'b::2026-12-21', umfang: 'dieser', termin: { ...termin, recurrence_rule: 'FREQ=WEEKLY' } }, null, s);
    expect(r?.map((a) => [a.methode, a.pfad])).toEqual([
      ['DELETE', '/api/events/b/instances/2026-12-21'],
      ['POST', '/api/events'],
    ]);
    expect(r?.[1]?.rumpf?.recurrence_rule).toBeNull();
  });

  it('termin_aendern: ab hier = kappen plus neue Serie mit Regel', () => {
    const r = kartenAufrufe('termin_aendern', { termin_id: 'b::2026-12-21', umfang: 'ab_hier', termin: { ...termin, recurrence_rule: 'FREQ=WEEKLY' } }, null, s);
    expect(r?.map((a) => [a.methode, a.pfad])).toEqual([
      ['POST', '/api/events/b/truncate?occ_date=2026-12-21'],
      ['POST', '/api/events'],
    ]);
    expect(r?.[1]?.rumpf?.recurrence_rule).toBe('FREQ=WEEKLY');
    const leer = kartenAufrufe('termin_aendern', { termin_id: 'b::2026-12-21', umfang: 'ab_hier', termin: { ...termin, recurrence_rule: '' } }, null, s);
    expect(leer?.[1]?.rumpf?.recurrence_rule).toBeNull();
  });

  it('termin_loeschen je Umfang, nie still die ganze Serie', () => {
    const pfad = (id: string, umfang: string | null) => kartenAufrufe('termin_loeschen', { termin_id: id, umfang }, null, s)?.map((a) => `${a.methode} ${a.pfad}`);
    expect(pfad('b::2026-12-21', 'dieser')).toEqual(['DELETE /api/events/b/instances/2026-12-21']);
    expect(pfad('b::2026-12-21', 'ab_hier')).toEqual(['POST /api/events/b/truncate?occ_date=2026-12-21']);
    expect(pfad('b::2026-12-21', 'alle')).toEqual(['DELETE /api/events/b']);
    expect(pfad('e1', null)).toEqual(['DELETE /api/events/e1']);
    expect(kartenAufrufe('termin_loeschen', {}, null, s)).toBeNull();
  });

  it('Aufgabe, Sitzung, Ziel', () => {
    expect(kartenAufrufe('aufgabe_anlegen', { aufgabe: { title: 'A', due_date: null } }, null, s)).toEqual([
      { methode: 'POST', pfad: '/api/todos', rumpf: { title: 'A', due_date: null } },
    ]);
    expect(kartenAufrufe('aufgabe_anlegen', { aufgabe: {} }, null, s)).toBeNull();
    expect(kartenAufrufe('aufgabe_erledigt', { aufgabe_id: 't1' }, null, s)).toEqual([{ methode: 'POST', pfad: '/api/todos/t1/complete' }]);
    expect(kartenAufrufe('sitzung_verschieben', { sitzung_id: 's1', aktion: 'dismissed' }, null, s)).toEqual([
      { methode: 'POST', pfad: '/api/habits/sessions/s1/action', rumpf: { action: 'dismissed' } },
    ]);
    expect(kartenAufrufe('ziel_anlegen', { ziel: { title: 'Z', date: '2026-12-21', priority: 'B' } }, null, s)?.[0]?.pfad).toBe('/api/goals');
    expect(kartenAufrufe('ziel_anlegen', { ziel: { title: 'Z' } }, null, s)).toBeNull();
  });

  it('Tagestyp: einzelner Tag auch am Wochenende, Zeitraum nur Werktage', () => {
    expect(kartenAufrufe('tagestyp_setzen', { von: '2026-12-26', bis: '2026-12-26', typ: 'krank' }, null, s)?.[0]?.rumpf).toEqual({
      von: '2026-12-26', bis: '2026-12-26', day_type: 'krank', half: false, nur_wochentage: false,
    });
    expect(kartenAufrufe('urlaub_bereich', { von: '2026-12-21', bis: '2026-12-31', typ: 'urlaub' }, null, s)?.[0]?.rumpf?.nur_wochentage).toBe(true);
    expect(kartenAufrufe('urlaub_bereich', { von: '2026-12-31', bis: '2026-12-21', typ: 'urlaub' }, null, s)).toBeNull();
    expect(kartenAufrufe('tagestyp_setzen', { von: '2026-12-21', bis: '2026-12-21' }, null, s)).toBeNull();
  });

  it('Pausenknoepfe gehen ueber /api/chat/aktion', () => {
    expect(kartenAufrufe('pause_aktion', { aktion: 'schieben', sitzung_id: 's1', minuten: 10 }, null, s)?.[0]?.rumpf).toEqual({
      aktion: 'schieben', session_id: 's1', minuten: 10,
    });
    expect(kartenAufrufe('pause_aktion', { aktion: 'schieben', minuten: 10 }, null, s)).toBeNull();
    expect(kartenAufrufe('pause_aktion', { aktion: 'verlaengern' }, null, s)?.[0]?.rumpf).toEqual({ aktion: 'verlaengern', minuten: 5 });
    expect(kartenAufrufe('pause_aktion', { aktion: 'timer_anhalten' }, null, s)?.[0]?.pfad).toBe('/api/chat/aktion');
    expect(kartenAufrufe('pause_aktion', { aktion: 'sprengen' }, null, s)).toBeNull();
  });

  it('unbekannte Art oder kaputte Daten fuehren nichts aus', () => {
    expect(kartenAufrufe('tag_planen', {}, null, s)).toBeNull();
  });

  it('plant eine Aufgabe an der Aufgabe selbst ein, nicht als Termin', () => {
    const daten = { aufgabe_id: 'a 1', start: '2026-11-06T09:00:00', ende: '2026-11-06T10:00:00' };
    expect(kartenAufrufe('aufgabe_einplanen', daten, null, s)).toEqual([
      { methode: 'POST', pfad: '/api/aufgaben/a%201/einplanen', rumpf: { start: daten.start, ende: daten.ende } },
    ]);
    expect(kartenAufrufe('aufgabe_einplanen', { ...daten, ende: daten.start }, null, s)).toBeNull();
    expect(kartenAufrufe('aufgabe_einplanen', { ...daten, start: 'morgen' }, null, s)).toBeNull();
    expect(kartenAufrufe('aufgabe_einplanen', { start: daten.start, ende: daten.ende }, null, s)).toBeNull();
    expect(kartenAufrufe('termin_loeschen', null, null, s)).toBeNull();
    expect(kartenAufrufe('termin_loeschen', [1], null, s)).toBeNull();
  });
});

describe('Rahmen', () => {
  it('kalenderVorgabe wie die App', () => {
    expect(kalenderVorgabe([{ id: 'a', name: 'Arbeit' }, { id: 'b', name: 'Termine' }])).toBe('b');
    expect(kalenderVorgabe([{ id: 'a', name: 'Arbeit' }])).toBe('a');
    expect(kalenderVorgabe([])).toBeNull();
  });

  it('pruefeFrage kappt den Verlauf und verwirft fremde Rollen', () => {
    expect(pruefeFrage({ nachricht: '  ' })).toHaveProperty('fehler');
    expect(pruefeFrage({ nachricht: 'x'.repeat(1001) })).toHaveProperty('fehler');
    const verlauf = Array.from({ length: 25 }, (_, i) => ({ rolle: i % 2 ? 'assistent' : 'nutzer', text: `z${i}` }));
    const r = pruefeFrage({ nachricht: 'hallo', verlauf: [...verlauf, { rolle: 'system', text: 'x' }] });
    expect('verlauf' in r && r.verlauf.length).toBe(20);
    expect('verlauf' in r && r.verlauf.at(-1)?.text).toBe('z24');
  });

  it('alsAntwort nimmt nur Lesbares', () => {
    expect(alsAntwort(null)).toBeNull();
    expect(alsAntwort({ detail: 'x' })).toBeNull();
    const a = alsAntwort({ antwort: 'Zwei.', karten: [{ id: 'k1', art: 'termin_loeschen', text: 'Kino', optionen: [{ text: 'Absagen', daten: { termin_id: 'e1' } }, { text: 'kaputt' }] }, { art: 'x' }], verworfen: [{ grund: 'g' }, {}] });
    expect(a?.karten).toHaveLength(1);
    expect(a?.karten[0]?.optionen).toHaveLength(1);
    expect(a?.verworfen).toEqual([{ art: null, grund: 'g' }]);
  });
});
