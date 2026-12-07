import { describe, expect, it } from 'vitest';
import { ursacheAusStatus, ursacheVon } from './zustand';

describe('ursacheAusStatus', () => {
  it('nennt den Dienst, wenn er nicht antwortet', () => {
    expect(ursacheAusStatus(0, 'Der Kalender')).toBe('Der Kalender ist gerade nicht erreichbar.');
    expect(ursacheAusStatus(502, 'Der Kalender')).toBe('Der Kalender antwortet gerade nicht.');
    expect(ursacheAusStatus(503)).toBe('Der Dienst antwortet gerade nicht.');
  });
  it('erklaert Anmeldung, Rechte und Eingaben', () => {
    expect(ursacheAusStatus(401)).toMatch(/Anmeldung/);
    expect(ursacheAusStatus(403)).toMatch(/Berechtigung/);
    expect(ursacheAusStatus(422)).toBe('Eine Angabe passt nicht.');
  });
  it('faellt bei unbekanntem Status auf die Zahl zurueck', () => {
    expect(ursacheAusStatus(500)).toBe('Der Dienst hat einen Fehler gemeldet (500).');
    expect(ursacheAusStatus(418)).toBe('Der Dienst meldet 418.');
  });
});

describe('ursacheVon', () => {
  it('liest das Statusfeld', () => {
    expect(ursacheVon({ status: 404, body: { message: 'x' } })).toBe('Das gibt es nicht mehr.');
  });
  it('macht aus einem fetch-Netzfehler die Erreichbarkeit', () => {
    expect(ursacheVon(new TypeError('fetch failed'), 'Die Post')).toBe('Die Post ist gerade nicht erreichbar.');
  });
  it('uebernimmt einen lesbaren Satz', () => {
    expect(ursacheVon(new Error('Der Server ist voll.'))).toBe('Der Server ist voll.');
  });
  it('gibt keine Rohantwort und keinen Stacktrace aus', () => {
    expect(ursacheVon(new Error('{"detail":"boom"}'))).toBe('Der Dienst ist gerade nicht erreichbar.');
    expect(ursacheVon('Error: x\n    at f (a.js:1)')).toBe('Der Dienst ist gerade nicht erreichbar.');
    expect(ursacheVon(undefined)).toBe('Der Dienst ist gerade nicht erreichbar.');
  });
});
