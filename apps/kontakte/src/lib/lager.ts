import type { Kontakt } from './typen';

export const LAGER_HERKUNFT = 'https://lager.home.arpa';

export function lagerKoepfe(origin: string | null): Record<string, string> {
  const k: Record<string, string> = { 'Cache-Control': 'no-store', Vary: 'Origin' };
  if (origin === LAGER_HERKUNFT) {
    k['Access-Control-Allow-Origin'] = origin;
    k['Access-Control-Allow-Credentials'] = 'true';
  }
  return k;
}

export interface Wahl {
  id: string;
  /** `null` bei verschluesselten Kontakten: den Namen kennt nur das Geraet mit dem Tresor. */
  name: string | null;
}

/** Nur Kennung und Name, sortiert; nichts weiter verlaesst die App. */
export function zurWahl(kontakte: Pick<Kontakt, 'id' | 'name' | 'chiffre'>[]): Wahl[] {
  return kontakte
    .map((k) => ({ id: k.id, name: k.chiffre ? null : k.name || null }))
    .sort((a, b) => {
      if (a.name === null || b.name === null) return a.name === null ? (b.name === null ? 0 : 1) : -1;
      return a.name.localeCompare(b.name, 'de');
    });
}
