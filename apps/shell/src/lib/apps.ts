import { appUrl, appsFuer } from '@saganta/ui';

export interface SagantaApp {
  id: string;
  name: string;
  description: string;
  icon: string;
  href: string;
  /** Tags steuern Sortierung und Filter im Launchpad. */
  tags: ('core' | 'productivity' | 'admin')[];
}

/**
 * Die Apps des Raums, in dem diese Anfrage ankam.
 *
 * Ohne `host` gilt der oeffentliche Raum. Die Shell selbst ist ausgenommen: von
 * ihr aus zeigt man nicht auf sie selbst.
 */
export function appsFallback(host?: string | null): SagantaApp[] {
  return appsFuer(host)
    .filter((a) => a.id !== 'shell')
    .map((a) => ({
      id: a.id,
      name: a.name,
      description: a.description,
      icon: a.icon,
      href: appUrl(a, host),
      tags: a.tags,
    }));
}

/** Rueckfall ohne Host-Kenntnis (oeffentlicher Raum). */
export const apps: SagantaApp[] = appsFallback(null);
