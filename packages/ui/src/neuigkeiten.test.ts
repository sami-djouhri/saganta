import { describe, expect, it } from 'vitest';
import { appAusHost, neuesterEintrag, wasNeuZeigen } from './neuigkeiten';

const heute = Date.parse('2026-12-12T12:00:00Z');
const m = {
  versionCode: 72,
  versionName: '0.41.0',
  changelog: 'Neu',
  neuigkeiten: [
    { versionCode: 71, versionName: '0.40.0', text: 'Alt', datum: '2026-12-01' },
    { versionCode: 72, versionName: '0.41.0', text: 'Neu', datum: '2026-12-10' },
  ],
};

describe('appAusHost', () => {
  it('kennt die Web-Apps mit Android-App, calendar heisst kalender', () => {
    expect(appAusHost('calendar.home.arpa')).toBe('kalender');
    expect(appAusHost('aufgaben.home.arpa')).toBe('aufgaben');
  });
  it('gibt fuer Apps ohne Android-App nichts', () => {
    expect(appAusHost('post.home.arpa')).toBeNull();
    expect(appAusHost('shell.home.arpa')).toBeNull();
    expect(appAusHost('localhost')).toBeNull();
  });
});

describe('wasNeuZeigen', () => {
  it('zeigt den neuesten Eintrag, wenn er neuer ist als der gesehene', () => {
    expect(wasNeuZeigen(m, 71, heute)?.text).toBe('Neu');
    expect(wasNeuZeigen(m, 72, heute)).toBeNull();
  });
  it('zeigt ohne Merkzettel nur Frisches', () => {
    expect(wasNeuZeigen(m, null, heute)?.versionCode).toBe(72);
    expect(wasNeuZeigen(m, null, Date.parse('2027-02-01'))).toBeNull();
  });
  it('nimmt bei alten Manifesten den changelog', () => {
    expect(neuesterEintrag({ versionCode: 5, versionName: '0.5.0', changelog: 'X', publishedAt: '2026-12-11T00:00:00Z' })?.datum).toBe('2026-12-11');
  });
  it('uebersteht kaputte Antworten', () => {
    expect(wasNeuZeigen(null, null, heute)).toBeNull();
    expect(wasNeuZeigen({ neuigkeiten: ['x', { text: '' }] }, null, heute)).toBeNull();
  });
});
