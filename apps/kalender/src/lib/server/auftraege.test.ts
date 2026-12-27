import { describe, expect, it } from 'vitest';
import { AUFBEWAHREN_MS, Auftragsbuch, LAUFEND_JE_KONTO } from './auftraege';

const warten = () => new Promise((r) => setTimeout(r, 0));

function buch() {
  let uhr = 1_000_000;
  let n = 0;
  const b = new Auftragsbuch(() => uhr, () => `a${++n}`);
  return { b, vor: (ms: number) => { uhr += ms; } };
}

describe('Auftragsbuch', () => {
  it('meldet erst laeuft, dann das Ergebnis', async () => {
    const { b, vor } = buch();
    let fertig!: (v: { status: number; rumpf: unknown }) => void;
    const id = b.starten('s1', () => new Promise((r) => { fertig = r; }))!;
    expect(b.abrufen('s1', id)?.zustand).toBe('laeuft');
    vor(30_000);
    fertig({ status: 200, rumpf: { antwort: 'ok' } });
    await warten();
    const a = b.abrufen('s1', id)!;
    expect(a.zustand).toBe('fertig');
    expect(a.ergebnis).toEqual({ antwort: 'ok' });
    expect(a.sekunden).toBe(30);
  });

  it('ein fremdes Konto sieht den Auftrag nicht', () => {
    const { b } = buch();
    const id = b.starten('s1', () => new Promise(() => {}))!;
    expect(b.abrufen('s2', id)).toBeNull();
  });

  it('Fehler des Dienstes und geworfene Fehler landen als fehler', async () => {
    const { b } = buch();
    const a = b.starten('s1', async () => ({ status: 502, rumpf: { fehler: 'Modell nicht erreichbar' } }))!;
    const c = b.starten('s1', async () => { throw new Error('weg'); })!;
    await warten();
    expect(b.abrufen('s1', a)).toMatchObject({ zustand: 'fehler', fehler: 'Modell nicht erreichbar', status: 502 });
    expect(b.abrufen('s1', c)).toMatchObject({ zustand: 'fehler', fehler: 'weg' });
  });

  it('begrenzt laufende Auftraege je Konto', () => {
    const { b } = buch();
    for (let i = 0; i < LAUFEND_JE_KONTO; i++) expect(b.starten('s1', () => new Promise(() => {}))).not.toBeNull();
    expect(b.starten('s1', () => new Promise(() => {}))).toBeNull();
    expect(b.starten('s2', () => new Promise(() => {}))).not.toBeNull();
  });

  it('alte Auftraege verfallen', async () => {
    const { b, vor } = buch();
    const id = b.starten('s1', async () => ({ status: 200, rumpf: {} }))!;
    await warten();
    vor(AUFBEWAHREN_MS + 1);
    expect(b.abrufen('s1', id)).toBeNull();
  });
});
