/**
 * Beschriftungen und Zieladressen der Verknüpfungstypen.
 *
 * Bewusst getrennt von `quellen.ts`: das dortige Suchen liest Zugangsdaten über
 * `$env/dynamic/private` und darf deshalb nie im Browser landen. Diese Datei
 * enthält nur Beschriftungen und Adressbildung; ein gemeinsames Modul hätte die
 * Server-Geheimnisse in das Browser-Bündel gezogen. (SvelteKit bricht den Build
 * dann ab; genau dieser Riegel hat die Trennung hier erzwungen.)
 */

import { appUrlById } from '@saganta/ui';
import type { VerknuepfungsTyp } from './types';

export const TYP_BESCHRIFTUNG: Record<VerknuepfungsTyp, string> = {
  termin: 'Termin',
  aufgabe: 'Aufgabe',
  ziel: 'Ziel',
  projekt: 'Projekt',
  kontakt: 'Kontakt',
  brief: 'Brief',
};

// Nur Namen aus der Icon-Registry in `@saganta/ui`. Ein unbekannter Name fällt
// dort nicht auf ein Ersatzsymbol zurück, sondern schreibt sich selbst als Text
// in die Seite, und das sieht aus wie ein Anzeigefehler.
export const TYP_SYMBOL: Record<VerknuepfungsTyp, string> = {
  termin: 'calendar',
  aufgabe: 'square-check',
  ziel: 'target',
  projekt: 'layout-dashboard',
  kontakt: 'users',
  brief: 'inbox',
};

export function zielAdresse(
  typ: VerknuepfungsTyp,
  ref: string,
  host?: string | null,
): string | null {
  switch (typ) {
    case 'termin':
      return `${appUrlById('calendar', host)}/?termin=${encodeURIComponent(ref)}`;
    case 'aufgabe':
      return `${appUrlById('aufgaben', host)}/?aufgabe=${encodeURIComponent(ref)}`;
    case 'ziel':
      // Ziele haben keine Einzelseite: sie gelten fuer einen Tag und stehen auf
      // der Tagesansicht. Dorthin zu zeigen ist richtiger, als eine Adresse zu
      // erfinden, die es nicht gibt.
      return `${appUrlById('aufgaben', host)}/`;
    case 'projekt':
      return `${appUrlById('projectdeck', host)}/projekte/${encodeURIComponent(ref)}`;
    case 'kontakt':
      return `${appUrlById('kontakte', host)}/k/${encodeURIComponent(ref)}`;
    case 'brief':
      return `${appUrlById('post', host)}/?brief=${encodeURIComponent(ref)}`;
    default:
      return null;
  }
}
