export interface Fokus {
  aufgabeId: string;
  titel: string;
  /** Wann die laufende Strecke begann; `null` = Pause. */
  laeuftSeitMs: number | null;
  /** Abgeschlossene Strecken. */
  bisherMs: number;
}

export function gesamtMs(f: Fokus, jetztMs: number): number {
  return f.bisherMs + (f.laeuftSeitMs === null ? 0 : Math.max(0, jetztMs - f.laeuftSeitMs));
}

export function pausiert(f: Fokus, jetztMs: number): Fokus {
  return f.laeuftSeitMs === null ? f : { ...f, laeuftSeitMs: null, bisherMs: gesamtMs(f, jetztMs) };
}

export function weiter(f: Fokus, jetztMs: number): Fokus {
  return f.laeuftSeitMs !== null ? f : { ...f, laeuftSeitMs: jetztMs };
}

export function minutenFuerDauer(ms: number): number {
  return Math.min(1440, Math.max(1, Math.round(ms / 60_000)));
}

/** Ab hier fragt das Abhaken nach, ob die Zeit stimmt: eine vergessene Messung ueber Nacht. */
export const RUECKFRAGE_AB_MS = 4 * 60 * 60_000;

/** `0:05:07` oder `5:07`. */
export function uhrText(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sek = String(s % 60).padStart(2, '0');
  return h > 0 ? `${h}:${String(m).padStart(2, '0')}:${sek}` : `${m}:${sek}`;
}

/** Liest einen gespeicherten Fokus; alles Unlesbare ist kein Fokus. */
export function fokusAus(text: string | null): Fokus | null {
  if (!text) return null;
  try {
    const f = JSON.parse(text) as Partial<Fokus>;
    if (typeof f.aufgabeId !== 'string' || !f.aufgabeId || typeof f.bisherMs !== 'number') return null;
    return {
      aufgabeId: f.aufgabeId,
      titel: typeof f.titel === 'string' ? f.titel : '',
      laeuftSeitMs: typeof f.laeuftSeitMs === 'number' ? f.laeuftSeitMs : null,
      bisherMs: f.bisherMs,
    };
  } catch {
    return null;
  }
}
