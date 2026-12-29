/**
 * Die privaten Notizen im Browser: Titel nachschlagen, suchen, Verweise auflösen.
 *
 * Der Dienst kennt private Titel nicht; was er bei Verweisen, Vorschlägen und
 * der Notiz-Wahl liefert, umfasst deshalb nur offene Notizen. Diese Datei
 * ergänzt die privaten aus dem entschlüsselten Bestand (`/bestand`).
 */
import { verweisSchluessel } from '#lib/markdown.ts';
import type { NotizKurz } from '#lib/types.ts';
import { textVerweise } from './anzeige';
import type { NotizKlartext } from './krypto';
import { tresor } from './tresor.svelte';

export interface PrivatEintrag {
  id: number;
  titel: string;
  inhalt: string;
  archiviert: boolean;
  notizbuch_id: number | null;
  tags: string[];
}

class Bestand {
  roh = $state<NotizKurz[]>([]);
  private geladen: Promise<void> | null = null;

  /** Einmal je Seite laden; `neu` erzwingt es (nach dem Speichern). */
  laden(neu = false): Promise<void> {
    if (this.geladen && !neu) return this.geladen;
    this.geladen = (async () => {
      try {
        const r = await fetch('/bestand', { headers: { Accept: 'application/json' } });
        if (r.ok) this.roh = (await r.json()) as NotizKurz[];
      } catch {
        /* ohne Bestand fehlen nur die privaten Vorschläge */
      }
      await tresor.alleOeffnen(this.roh.map((n) => n.chiffre));
    })();
    return this.geladen;
  }

  /** Private Notizen, entschlüsselt, soweit offen; gesperrt bleibt die Liste leer. */
  get eintraege(): PrivatEintrag[] {
    const klar = tresor.klar;
    const aus: PrivatEintrag[] = [];
    for (const n of this.roh) {
      if (!n.privat) continue;
      const k: NotizKlartext | undefined = n.chiffre ? klar[n.chiffre] : undefined;
      if (k) aus.push({ id: n.id, titel: k.titel, inhalt: k.inhalt, archiviert: n.archiviert, notizbuch_id: n.notizbuch_id, tags: k.tags });
    }
    return aus;
  }

  /** Alle Titel (offene vom Dienst, private entschlüsselt), für das Auflösen von [[ ]]. */
  get alleTitel(): { id: number; titel: string }[] {
    const offen = this.roh.filter((n) => !n.privat && n.titel).map((n) => ({ id: n.id, titel: n.titel }));
    return [...offen, ...this.eintraege.map((e) => ({ id: e.id, titel: e.titel }))];
  }

  titel(id: number): string | null {
    return this.eintraege.find((e) => e.id === id)?.titel ?? null;
  }

  /** Private Titel, die die Eingabe enthalten (für [[ und die Notiz-Wahl). */
  suchen(anfrage: string, ohne?: number): { id: number; titel: string; archiviert: boolean }[] {
    const q = verweisSchluessel(anfrage);
    return this.eintraege
      .filter((e) => e.id !== ohne && e.titel && (!q || verweisSchluessel(e.titel).includes(q)))
      .slice(0, 10)
      .map((e) => ({ id: e.id, titel: e.titel, archiviert: e.archiviert }));
  }

  /** Private Notizen, die per [[Titel]] auf diesen Titel verweisen. */
  erwaehntIn(titel: string, ohne: number): PrivatEintrag[] {
    const s = verweisSchluessel(titel);
    if (!s) return [];
    return this.eintraege.filter((e) => e.id !== ohne && textVerweise(e.inhalt).some((t) => verweisSchluessel(t) === s));
  }

  /** Titel → Kennung über den ganzen Bestand. Bei gleichem Titel gewinnt die zuletzt geänderte. */
  aufloesen(titel: string): number | null {
    const s = verweisSchluessel(titel);
    if (!s) return null;
    const geaendert = new Map(this.roh.map((n) => [n.id, n.geaendert_am]));
    let best: { id: number; am: string } | null = null;
    for (const e of this.alleTitel) {
      if (verweisSchluessel(e.titel) !== s) continue;
      const am = geaendert.get(e.id) ?? '';
      if (!best || am > best.am) best = { id: e.id, am };
    }
    return best?.id ?? null;
  }
}

export const bestand = new Bestand();
