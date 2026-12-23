
export type Zustand = 'laeuft' | 'fertig' | 'fehler';

export interface Auftrag {
  sub: string;
  start: number;
  zustand: Zustand;
  ergebnis?: unknown;
  fehler?: string;
  status?: number;
}

/** Wie lange ein abgeschlossener Auftrag abrufbar bleibt. */
export const AUFBEWAHREN_MS = 10 * 60 * 1000;
/** Mehr gleichzeitig laufende Fragen je Konto lehnt der Dienst ab. */
export const LAUFEND_JE_KONTO = 3;

export class Auftragsbuch {
  private auftraege = new Map<string, Auftrag>();

  constructor(
    private jetzt: () => number = Date.now,
    private kennung: () => string = () => crypto.randomUUID(),
  ) {}

  /** Startet `arbeit` und gibt die Kennung zurueck, oder null bei zu vielen laufenden. */
  starten(sub: string, arbeit: () => Promise<{ status: number; rumpf: unknown }>): string | null {
    this.aufraeumen();
    const laufend = [...this.auftraege.values()].filter((a) => a.sub === sub && a.zustand === 'laeuft');
    if (laufend.length >= LAUFEND_JE_KONTO) return null;
    const id = this.kennung();
    const auftrag: Auftrag = { sub, start: this.jetzt(), zustand: 'laeuft' };
    this.auftraege.set(id, auftrag);
    arbeit().then(
      ({ status, rumpf }) => {
        auftrag.status = status;
        if (status >= 200 && status < 300) {
          auftrag.zustand = 'fertig';
          auftrag.ergebnis = rumpf;
        } else {
          auftrag.zustand = 'fehler';
          const f = (rumpf as { fehler?: unknown } | null)?.fehler;
          auftrag.fehler = typeof f === 'string' ? f : `Antwort ${status}`;
        }
      },
      (err: unknown) => {
        auftrag.zustand = 'fehler';
        auftrag.fehler = err instanceof Error ? err.message : String(err);
      },
    );
    return id;
  }

  /** Stand eines Auftrags fuer genau diesen `sub`, sonst null. */
  abrufen(sub: string, id: string): (Auftrag & { sekunden: number }) | null {
    this.aufraeumen();
    const a = this.auftraege.get(id);
    if (!a || a.sub !== sub) return null;
    return { ...a, sekunden: Math.round((this.jetzt() - a.start) / 1000) };
  }

  private aufraeumen(): void {
    const grenze = this.jetzt() - AUFBEWAHREN_MS;
    for (const [id, a] of this.auftraege) {
      if (a.start < grenze) this.auftraege.delete(id);
    }
  }
}

/** Das eine Buch dieses Prozesses. */
export const auftragsbuch = new Auftragsbuch();
