import {
  chiffreOeffnen,
  dateiEntschluesseln,
  notizOeffnen,
  notizSchluesselOeffnen,
  notizTresorAnlegen,
  passphraseNeuVerpacken,
  sichererKontext,
  tagebuchOeffnen,
  wurzelErzeugen,
  type NotizKlartext,
  type NotizPakete,
  type Schluessel,
  type TagebuchPakete,
} from './krypto';

export const LEERLAUF_MS = 15 * 60 * 1000;
const DB_NAME = 'saganta-notizen-sicht';
const KANAL = 'saganta-notizen-sicht';

export type SichtZustand =
  | 'unbekannt'
  | 'ohne-tresor' // kein Notiz-Tresor, alles Klartext wie bisher (bis zum ersten Entsperren)
  | 'gesperrt'
  | 'offen'
  | 'tagebuch-fehlt'
  | 'nicht-erreichbar'
  | 'kein-sicherer-kontext';

interface TresorAntwort {
  tagebuch_status: 'ok' | 'fehlt' | 'nicht_erreichbar';
  tagebuch: TagebuchPakete | null;
  notizen: NotizPakete | null;
}

interface Abgelegt {
  schluessel: Schluessel;
  zuletzt: number;
}

// --- IndexedDB, so klein wie möglich ---------------------------------------

function dbOeffnen(): Promise<IDBDatabase> {
  return new Promise((ok, fehler) => {
    const anfrage = indexedDB.open(DB_NAME, 1);
    anfrage.onupgradeneeded = () => anfrage.result.createObjectStore('sitzung');
    anfrage.onsuccess = () => ok(anfrage.result);
    anfrage.onerror = () => fehler(anfrage.error);
  });
}

async function ablage<T>(art: 'lesen' | 'schreiben' | 'loeschen', wert?: Abgelegt): Promise<T | undefined> {
  const db = await dbOeffnen();
  try {
    return await new Promise<T | undefined>((ok, fehler) => {
      const tx = db.transaction('sitzung', art === 'lesen' ? 'readonly' : 'readwrite');
      const s = tx.objectStore('sitzung');
      const anfrage = art === 'lesen' ? s.get('aktiv') : art === 'schreiben' ? s.put(wert, 'aktiv') : s.delete('aktiv');
      anfrage.onsuccess = () => ok(art === 'lesen' ? (anfrage.result as T) : undefined);
      anfrage.onerror = () => fehler(anfrage.error);
    });
  } finally {
    db.close();
  }
}

// --- Der Zustand -------------------------------------------------------------

class Tresor {
  zustand = $state<SichtZustand>('unbekannt');
  /** Entschlüsselte Notizen, nach ihrem Chiffrat. Nur im Speicher. */
  klar = $state<Record<string, NotizKlartext>>({});
  /** Gibt es einen Notiz-Tresor? Dann ist privat die Vorgabe. */
  eingerichtet = $state(false);
  meldung = $state('');
  /** Name und Typ verschlüsselter Anhänge, nach Chiffrat. Nur im Speicher. */
  meta = $state<Record<string, { dateiname: string; mime: string }>>({});

  private schluessel: Schluessel | null = null;
  private pakete: TresorAntwort | null = null;
  private kanal: BroadcastChannel | null = null;
  private uhr: ReturnType<typeof setInterval> | undefined;
  private zuletztGemeldet = 0;
  private laeuft = new Map<string, Promise<NotizKlartext | null>>();

  get offen(): boolean {
    return this.zustand === 'offen';
  }

  async starten(): Promise<void> {
    if (typeof window === 'undefined' || this.zustand !== 'unbekannt') return;
    if (!sichererKontext()) {
      this.zustand = 'kein-sicherer-kontext';
      return;
    }
    this.kanal = new BroadcastChannel(KANAL);
    this.kanal.onmessage = (e) => {
      if (e.data === 'gesperrt') this.sperrenOrtlich();
      if (e.data === 'offen' && !this.offen) void this.sitzungUebernehmen();
    };
    for (const art of ['pointerdown', 'keydown']) window.addEventListener(art, () => this.genutzt(), { passive: true });
    this.uhr = setInterval(() => void this.ablaufPruefen(), 30_000);
    await this.paketeLaden();
    if (this.eingerichtet) await this.sitzungUebernehmen();
  }

  private async paketeLaden(): Promise<void> {
    try {
      const r = await fetch('/tresor', { headers: { Accept: 'application/json' } });
      if (!r.ok) throw new Error(String(r.status));
      this.pakete = (await r.json()) as TresorAntwort;
    } catch {
      this.zustand = 'nicht-erreichbar';
      return;
    }
    this.eingerichtet = this.pakete.notizen !== null;
    if (this.pakete.tagebuch_status === 'fehlt') this.zustand = this.eingerichtet ? 'gesperrt' : 'tagebuch-fehlt';
    else if (this.pakete.tagebuch_status !== 'ok') this.zustand = 'nicht-erreichbar';
    else this.zustand = this.eingerichtet ? 'gesperrt' : 'ohne-tresor';
  }

  private async sitzungUebernehmen(): Promise<void> {
    const a = await ablage<Abgelegt>('lesen').catch(() => undefined);
    if (!a) return;
    if (Date.now() - a.zuletzt > LEERLAUF_MS) {
      await this.sperren();
      return;
    }
    this.schluessel = a.schluessel;
    this.zustand = 'offen';
  }

  /**
   * Mit Passphrase oder Notfallzettel öffnen. Gibt es noch keinen Notiz-Tresor,
   * entsteht er hier, und der Dienst versiegelt dabei den Bestand.
   */
  async entsperren(geheimnis: string, mitNotfallzettel = false): Promise<{ versiegelt?: number }> {
    this.meldung = '';
    if (!this.pakete) await this.paketeLaden();
    const p = this.pakete;
    if (!p?.tagebuch) throw new Error('Der Tagebuch-Tresor ist nicht erreichbar.');
    const dek = await tagebuchOeffnen(p.tagebuch, geheimnis, mitNotfallzettel);
    let ergebnis: { versiegelt?: number } = {};
    if (p.notizen) {
      this.schluessel = await notizSchluesselOeffnen(dek, p.notizen);
    } else {
      const neu = await notizTresorAnlegen(dek);
      const r = await fetch('/tresor', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(neu.pakete),
      });
      if (r.status === 409) {
        // Ein anderes Gerät war schneller: dessen Tresor gilt, neu laden.
        this.pakete = null;
        await this.paketeLaden();
        return this.entsperren(geheimnis, mitNotfallzettel);
      }
      if (!r.ok) throw new Error(`Einrichten fehlgeschlagen (${r.status}).`);
      ergebnis = (await r.json()) as { versiegelt: number };
      this.pakete = { ...p, notizen: neu.pakete };
      this.eingerichtet = true;
      this.schluessel = neu.schluessel;
    }
    await ablage('schreiben', { schluessel: this.schluessel, zuletzt: Date.now() }).catch(() => undefined);
    this.zustand = 'offen';
    this.kanal?.postMessage('offen');
    return ergebnis;
  }

  /**
   * Die Passphrase wechseln: im Gerät neu verpacken, dann an die Wurzel.
   *
   * Gilt für alles, was an der einen Passphrase hängt (Notizen, Kontakte).
   * Die Pakete werden vorher frisch geholt, damit ein Wechsel auf einem
   * anderen Gerät nicht mit einem veralteten Stand überschrieben wird.
   */
  async passphraseWechseln(geheimnis: string, mitNotfallzettel: boolean, neu: string): Promise<void> {
    const frisch = await fetch('/tresor', { headers: { Accept: 'application/json' } }).catch(() => null);
    const p = frisch?.ok ? ((await frisch.json()) as TresorAntwort) : null;
    if (!p?.tagebuch || p.tagebuch_status !== 'ok') throw new Error('Der Schlüsseldienst antwortet gerade nicht.');
    const paket = await passphraseNeuVerpacken(p.tagebuch, geheimnis, mitNotfallzettel, neu);
    const r = await fetch('/tresor/passphrase', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(paket),
    });
    if (r.status === 503) throw new Error('Der Schlüsseldienst antwortet nicht. Die Passphrase ist unverändert.');
    if (!r.ok) throw new Error(`Wechsel fehlgeschlagen (${r.status}). Die Passphrase ist unverändert.`);
    const antwort = (await r.json()) as { tagebuch: TagebuchPakete };
    this.pakete = { ...p, tagebuch: antwort.tagebuch ?? { ...p.tagebuch, ...paket } };
  }

  async wurzelAnlegen(passphrase: string): Promise<string> {
    const { pakete, notfallzettel } = await wurzelErzeugen(passphrase);
    const r = await fetch('/tresor/wurzel', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(pakete),
    });
    if (r.status === 409) {
      // Ein anderes Gerät war schneller: dessen Wurzel gilt, nichts überschrieben.
      this.pakete = null;
      await this.paketeLaden();
      throw new Error('Für dieses Konto gibt es schon einen Tresor. Mit dessen Passphrase entsperren.');
    }
    if (r.status === 503) throw new Error('Der Schlüsseldienst antwortet nicht. Es wurde nichts angelegt.');
    if (!r.ok) throw new Error(`Anlegen fehlgeschlagen (${r.status}). Es wurde nichts angelegt.`);
    this.pakete = { tagebuch_status: 'ok', tagebuch: pakete, notizen: this.pakete?.notizen ?? null };
    this.zustand = this.eingerichtet ? 'gesperrt' : 'ohne-tresor';
    return notfallzettel;
  }

  async sperren(): Promise<void> {
    await ablage('loeschen').catch(() => undefined);
    this.sperrenOrtlich();
    this.kanal?.postMessage('gesperrt');
  }

  private sperrenOrtlich(): void {
    this.schluessel = null;
    this.klar = {};
    this.meta = {};
    this.laeuft.clear();
    if (this.eingerichtet) this.zustand = 'gesperrt';
  }

  private genutzt(): void {
    if (!this.offen || !this.schluessel) return;
    const jetzt = Date.now();
    // Höchstens alle 30 s schreiben; mehr Genauigkeit braucht eine 15-Minuten-Frist nicht.
    if (jetzt - this.zuletztGemeldet < 30_000) return;
    this.zuletztGemeldet = jetzt;
    void ablage('schreiben', { schluessel: this.schluessel, zuletzt: jetzt }).catch(() => undefined);
  }

  private async ablaufPruefen(): Promise<void> {
    if (!this.offen) return;
    const a = await ablage<Abgelegt>('lesen').catch(() => undefined);
    if (!a || Date.now() - a.zuletzt > LEERLAUF_MS) await this.sperren();
  }

  /** Die Schlüssel für Schreibwege (Speichern, Anhänge, Teilen); null, wenn gesperrt. */
  get aktiv(): Schluessel | null {
    return this.offen ? this.schluessel : null;
  }

  /** Ein Chiffrat öffnen, einmal je Chiffrat; null, wenn gesperrt oder defekt. */
  oeffnen(chiffre: string | null | undefined): Promise<NotizKlartext | null> {
    if (!chiffre || !this.schluessel) return Promise.resolve(null);
    const schon = this.klar[chiffre];
    if (schon) return Promise.resolve(schon);
    const laufend = this.laeuft.get(chiffre);
    if (laufend) return laufend;
    const s = this.schluessel;
    const p = notizOeffnen(chiffre, s)
      .then((k) => {
        if (this.schluessel === s) this.klar[chiffre] = k;
        return k;
      })
      .catch(() => null)
      .finally(() => this.laeuft.delete(chiffre));
    this.laeuft.set(chiffre, p);
    return p;
  }

  /** Name und Typ eines verschlüsselten Anhangs. */
  async metaOeffnen(chiffre: string | null | undefined): Promise<void> {
    if (!chiffre || !this.schluessel || this.meta[chiffre]) return;
    try {
      const m = await chiffreOeffnen<{ dateiname?: string; mime?: string }>(chiffre, this.schluessel);
      this.meta[chiffre] = { dateiname: m.dateiname || 'anhang', mime: m.mime || 'application/octet-stream' };
    } catch {
      /* bleibt ohne Namen */
    }
  }

  /** Einen verschlüsselten Anhang holen und öffnen; null, wenn gesperrt. */
  async dateiHolen(url: string, mime: string): Promise<Blob | null> {
    if (!this.schluessel) return null;
    const r = await fetch(url);
    if (!r.ok) throw new Error(String(r.status));
    return new Blob([await dateiEntschluesseln(await r.arrayBuffer(), this.schluessel)], { type: mime });
  }

  /** Viele auf einmal, für Listen. */
  async alleOeffnen(chiffren: (string | null | undefined)[]): Promise<void> {
    await Promise.all(chiffren.map((c) => this.oeffnen(c)));
  }

  beenden(): void {
    clearInterval(this.uhr);
    this.kanal?.close();
  }
}

export const tresor = new Tresor();
