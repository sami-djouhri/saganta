/**
 * Der Fokus als geteilter Zustand fuer alle Seiten, gespiegelt in den
 * localStorage. Das Band im Layout zeigt ihn, der Dialog startet ihn.
 */
import { browser } from '$app/environment';
import { fokusAus, pausiert, weiter, type Fokus } from './fokus';

const SCHLUESSEL = 'saganta-aufgaben-fokus';

class FokusSpeicher {
  aktiv = $state<Fokus | null>(null);

  constructor() {
    if (!browser) return;
    this.aktiv = fokusAus(localStorage.getItem(SCHLUESSEL));
    // Ein zweiter Tab haelt denselben Stand.
    window.addEventListener('storage', (e) => {
      if (e.key === SCHLUESSEL) this.aktiv = fokusAus(e.newValue);
    });
  }

  private schreibe(f: Fokus | null): void {
    this.aktiv = f;
    if (!browser) return;
    if (f) localStorage.setItem(SCHLUESSEL, JSON.stringify(f));
    else localStorage.removeItem(SCHLUESSEL);
  }

  /** Startet den Fokus; dieselbe Aufgabe laeuft weiter, eine andere ersetzt die alte. */
  starten(aufgabeId: string, titel: string): void {
    const alt = this.aktiv;
    if (alt && alt.aufgabeId === aufgabeId) this.schreibe(weiter(alt, Date.now()));
    else this.schreibe({ aufgabeId, titel, laeuftSeitMs: Date.now(), bisherMs: 0 });
  }

  pause(): void {
    if (this.aktiv) this.schreibe(pausiert(this.aktiv, Date.now()));
  }

  weiter(): void {
    if (this.aktiv) this.schreibe(weiter(this.aktiv, Date.now()));
  }

  beenden(): void {
    this.schreibe(null);
  }
}

export const fokus = new FokusSpeicher();
