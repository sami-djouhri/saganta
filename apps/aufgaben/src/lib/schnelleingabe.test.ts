import { describe, expect, it } from 'vitest';
import { endeAus, schnelleingabe, startAus } from './schnelleingabe';

const heute = '2026-11-15';
const jetzt = '14:00';
const projekte = { garten: 'Garten', 'saganta-aufgaben': 'Saganta Aufgaben' };
const listen = [
  { id: 'l1', name: 'Haushalt' },
  { id: 'l2', name: 'Gesundheit' },
];
const lies = (text: string) => schnelleingabe(text, heute, jetzt, projekte, listen);

describe('schnelleingabe', () => {
  it('alles in einer zeile', () => {
    const e = lies('Zahnarzt anrufen morgen 9 Uhr !hoch #garten 15 min');
    expect(e.titel).toBe('Zahnarzt anrufen');
    expect(e.faellig).toBe('2026-11-16');
    expect(e.uhrzeit).toBe('09:00');
    expect(e.prioritaet).toBe('hoch');
    expect(e.projekt).toBe('garten');
    expect(e.dauerMin).toBe(15);
    expect(e.etiketten).toEqual(['fällig morgen', 'um 09:00', '15 min', 'Hoch', 'Garten']);
  });

  it('ohne kuerzel bleibt die zeile unberuehrt', () => {
    const e = lies('Morgenroutine aufschreiben');
    expect(e.titel).toBe('Morgenroutine aufschreiben');
    expect(e.etiketten).toEqual([]);
  });

  it('nur ein kuerzel ist selbst der titel', () => {
    const e = lies('Morgen');
    expect(e.titel).toBe('Morgen');
    expect(e.faellig).toBeNull();
  });

  it('wochentag ist der naechste, heute zaehlt mit', () => {
    expect(lies('Steuer am Freitag').faellig).toBe('2026-11-20');
    expect(lies('Steuer am Freitag').titel).toBe('Steuer');
    expect(lies('Wäsche sonntag').faellig).toBe('2026-11-15');
    expect(lies('Bericht nächste Woche').faellig).toBe('2026-11-16');
    expect(lies('Paket in 3 Tagen').faellig).toBe('2026-11-18');
    expect(lies('Paket in 2 Wochen').faellig).toBe('2026-11-29');
  });

  it('datum mit und ohne jahr, vergangenes rutscht ins naechste jahr', () => {
    expect(lies('Geschenke bis 24.12.').faellig).toBe('2026-12-24');
    expect(lies('Geschenke bis 24.12.').titel).toBe('Geschenke');
    expect(lies('Urlaub buchen 3.1.').faellig).toBe('2027-01-03');
    expect(lies('TÜV 1.3.2027').faellig).toBe('2027-03-01');
    expect(lies('Termin 31.2.').titel).toBe('Termin 31.2.');
  });

  it('uhrzeiten in ihren schreibweisen', () => {
    expect(lies('Call 9:30').uhrzeit).toBe('09:30');
    expect(lies('Training um 18').uhrzeit).toBe('18:00');
    expect(lies('Training um 18 Uhr').titel).toBe('Training');
    expect(lies('Bus 7.15 Uhr').uhrzeit).toBe('07:15');
    expect(lies('Anruf um 20uhr').uhrzeit).toBe('20:00');
    expect(lies('Anruf um 20uhr').titel).toBe('Anruf');
  });

  it('uhrzeit ohne tag ist heute oder, wenn vorbei, morgen', () => {
    expect(lies('Kochen 18:00').faellig).toBe('2026-11-15');
    expect(lies('Joggen 7:00').faellig).toBe('2026-11-16');
  });

  it('zahlen ohne einheit sind keine uhrzeit', () => {
    const e = lies('3 Kisten Wasser holen');
    expect(e.titel).toBe('3 Kisten Wasser holen');
    expect(e.uhrzeit).toBeNull();
    expect(lies('25:00 ansehen').titel).toBe('25:00 ansehen');
  });

  it('bereich vor projekt, unbekanntes hashtag bleibt im titel', () => {
    expect(lies('Fenster putzen #haushalt').listeId).toBe('l1');
    expect(lies('Fehler prüfen #SagantaAufgaben').projekt).toBe('saganta-aufgaben');
    const e = lies('Bild #urlaub hochladen');
    expect(e.titel).toBe('Bild #urlaub hochladen');
    expect(e.projekt).toBeNull();
  });

  it('prioritaet und dauer in kurzform', () => {
    expect(lies('Keller !n').prioritaet).toBe('niedrig');
    expect(lies('Rechnung !!').prioritaet).toBe('hoch');
    expect(lies('Garten 1,5h').dauerMin).toBe(90);
    expect(lies('Garten 2 Stunden').dauerMin).toBe(120);
  });

  it('nur das erste datum zaehlt, das zweite bleibt text', () => {
    const e = lies('Montag den Bericht für Dienstag vorbereiten');
    expect(e.faellig).toBe('2026-11-16');
    expect(e.titel).toBe('den Bericht für Dienstag vorbereiten');
  });

  it('start und ende fuer den dienst', () => {
    expect(startAus('2026-11-16', '09:00')).toBe('2026-11-16T09:00:00');
    expect(endeAus('2026-11-16T09:00:00', null)).toBe('2026-11-16T09:30:00');
    expect(endeAus('2026-11-16T09:00:00', 90)).toBe('2026-11-16T10:30:00');
    expect(endeAus('2026-11-16T23:45:00', 30)).toBe('2026-11-17T00:15:00');
  });
});
