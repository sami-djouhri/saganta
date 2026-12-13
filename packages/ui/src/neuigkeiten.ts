/**
 * „Was ist neu?" in den Web-Apps: der neueste Eintrag aus dem Update-Manifest
 * der gleichnamigen Android-App (Liste `neuigkeiten`, geschrieben von
 * `saganta-android/neuigkeiten.py`), einmal je Fassung und Browser.
 *
 * Abgerufen wird gleiche Herkunft unter `/_saganta/neuigkeiten/<app>.json`;
 * die Route steht im Tardis-Vhost der Web-Apps und reicht nur Manifeste der
 * Ablage durch. So bleiben CSP und CORS unberuehrt.
 */

export interface Neuigkeit {
  versionCode: number;
  versionName: string;
  text: string;
  datum?: string;
}

/** Hosts, deren Manifest anders heisst als der erste Namensteil. */
const ABWEICHEND: Record<string, string> = { calendar: 'kalender' };
/** Web-Apps mit einer Android-App gleichen Inhalts; die uebrigen haben kein Manifest. */
const MIT_APP = new Set(['aufgaben', 'kalender', 'kontakte', 'news', 'notizen', 'projectdeck']);

export const NEUIGKEITEN_SCHLUESSEL = 'saganta-wasneu-gesehen';
/** Ein Browser ohne Merkzettel sieht nur Eintraege, die hoechstens so alt sind. */
export const FRISCH_TAGE = 14;

/** Manifestname zum Hostnamen, oder null, wenn diese Web-App keine Android-App hat. */
export function appAusHost(host: string): string | null {
  const erster = host.split('.')[0]?.toLowerCase() ?? '';
  const name = ABWEICHEND[erster] ?? erster;
  return MIT_APP.has(name) ? name : null;
}

/** Neuester Eintrag, sonst `changelog` als Eintrag der Fassung im Manifest. */
export function neuesterEintrag(m: unknown): Neuigkeit | null {
  if (!m || typeof m !== 'object') return null;
  const o = m as Record<string, unknown>;
  let liste: Neuigkeit[] = Array.isArray(o.neuigkeiten)
    ? (o.neuigkeiten as Neuigkeit[]).filter(
        (e) => e && typeof e.versionCode === 'number' && typeof e.text === 'string' && e.text.trim() !== '',
      )
    : [];
  if (!liste.length && typeof o.versionCode === 'number' && typeof o.changelog === 'string' && o.changelog.trim()) {
    liste = [
      {
        versionCode: o.versionCode,
        versionName: String(o.versionName ?? o.versionCode),
        text: o.changelog,
        datum: typeof o.publishedAt === 'string' ? o.publishedAt.slice(0, 10) : undefined,
      },
    ];
  }
  return liste.sort((a, b) => b.versionCode - a.versionCode)[0] ?? null;
}

/**
 * Was der Hinweis zeigt: der neueste Eintrag, wenn er neuer ist als der
 * zuletzt gesehene; ohne Merkzettel nur, wenn er frisch ist.
 */
export function wasNeuZeigen(m: unknown, gesehen: number | null, heute: number): Neuigkeit | null {
  const e = neuesterEintrag(m);
  if (!e) return null;
  if (gesehen !== null) return e.versionCode > gesehen ? e : null;
  const t = Date.parse(e.datum ?? '');
  return !Number.isNaN(t) && heute - t <= FRISCH_TAGE * 864e5 ? e : null;
}
