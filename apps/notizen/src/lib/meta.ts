import { PUBLIC_NOTIZEN_KURZ_BASIS } from '$app/env/public';

export const APP_ID = 'notizen';
export const APP_NAME = 'Notizen';

export const NAV = [
  { href: '/', label: 'Alle Notizen', kurz: 'Notizen', icon: 'pen' },
  { href: '/netz', label: 'Netz', icon: 'share-2' },
  { href: '/freigaben', label: 'Geteilte Links', kurz: 'Geteilt', icon: 'globe' },
  { href: '/papierkorb', label: 'Papierkorb', icon: 'trash' },
] as const;

/** Was von einem konfigurierten Kurz-Namen zu halten ist. */
export type KurzBasisBefund =
  | { brauchbar: true; basis: string }
  | { brauchbar: false; roh: string; grund: string };

export function kurzBasisPruefen(roh: string | undefined | null): KurzBasisBefund | null {
  const wert = (roh ?? '').trim();
  if (!wert) return null;

  let zerlegt: URL;
  try {
    zerlegt = new URL(wert);
  } catch {
    return {
      brauchbar: false,
      roh: wert,
      grund: 'keine vollstaendige Adresse (Schema fehlt, z. B. https://n.example.org)',
    };
  }
  if (zerlegt.protocol !== 'https:' && zerlegt.protocol !== 'http:') {
    return { brauchbar: false, roh: wert, grund: `Protokoll ${zerlegt.protocol} ist keine Webadresse` };
  }
  if (zerlegt.search || zerlegt.hash) {
    // Ein Fragment waere hier besonders heikel: an diese Adresse haengt die App
    // bei verschluesselten Freigaben den Schluessel als Fragment an, und zwei
    // davon in einer Adresse ergeben einen Link, der den Schluessel verliert.
    return { brauchbar: false, roh: wert, grund: 'Abfrage- oder Fragmentteil gehoert nicht in die Basis' };
  }

  return { brauchbar: true, basis: wert.replace(/\/$/, '') };
}

export function freigabeBasis(origin: string): string {
  const befund = kurzBasisPruefen(PUBLIC_NOTIZEN_KURZ_BASIS);
  if (befund?.brauchbar) return befund.basis;
  return `${origin.replace(/\/$/, '')}/n`;
}

/**
 * Der Rueckweg, der immer traegt: der Ursprung, ueber den der Nutzer gerade da
 * ist. Er muss nicht geprueft werden, denn waere er nicht erreichbar, haette
 * der Nutzer diese Seite nicht vor sich.
 */
export function eigeneBasis(origin: string): string {
  return `${origin.replace(/\/$/, '')}/n`;
}
