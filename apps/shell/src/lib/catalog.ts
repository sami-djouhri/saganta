
import { appUrl, appsFuer, type SagantaApp } from '@saganta/ui';

// ── Downloads (Proton-Stil) ──────────────────────────────────────────────────

export type Platform = 'web' | 'android' | 'windows' | 'linux';

export interface PlatformInfo {
  id: Platform;
  label: string;
  icon: string;
}

export const platforms: PlatformInfo[] = [
  { id: 'web', label: 'Browser', icon: 'globe' },
  { id: 'android', label: 'Android', icon: 'smartphone' },
  { id: 'linux', label: 'Linux', icon: 'monitor' },
  { id: 'windows', label: 'Windows', icon: 'monitor' },
];

export const artefaktPlattformen: Platform[] = ['android', 'linux'];

export type DownloadStatus = 'available' | 'soon';

export interface AppDownload {
  /** Kennung im App-Katalog (`packages/ui/src/apps.ts`). */
  id: string;
  /** Name des Release-Artefakts im Downloads-Volume. */
  release: string;
  name: string;
  description: string;
  icon: string;
  /** Adresse der Browser-Fassung im Raum des Aufrufers. */
  web: string;
  /** Nur diese Plattformen zeigen einen Knopf. Fehlt das Feld: alle. */
  plattformen?: Platform[];
}

/**
 * Laengerer Text je App fuer die Download-Seite.
 *
 * Bewusst ein Zusatz und keine zweite Liste: fehlt ein Eintrag, gilt die
 * Beschreibung aus dem App-Katalog. Eine neue App ist damit sofort sichtbar,
 * nur knapper beschrieben -- und nicht erst dann, wenn jemand hier nachtraegt.
 */
const ZUSATZTEXT: Record<string, string> = {
  calendar:
    'Termine, Aufgaben, Tagesziele und Schichtplanung. Geburtstage als Overlay aus den Kontakten.',
  aufgaben: 'Aufgaben, Tagesziele und der geplante Tag, verknüpft mit Projekten und Notizen.',
  notizen:
    'Notizbücher mit Markdown, verknüpft mit Terminen, Aufgaben und Projekten. Freigaben für einzelne Notizen.',
  post: 'Physische Briefe (Scan, OCR, Ablage) und alle E-Mail-Konten, gebündelt in einer Inbox.',
  news: 'Feeds, Trends und Lesezeichen pro Profil, ohne Algorithmus-Rauschen.',
  projectdeck: 'Projekte, Entscheidungen und Fristen. Die ruhige Kommandozentrale.',
  tagebuch:
    'Tageseinträge, im Browser verschlüsselt. Der Server verwahrt nur das Chiffrat, es gibt keine Suche darin.',
  assets: 'Geräte, Garantien und Marktwerte. Wertsachen und Elektronik mit Zeitwert.',
  fitness: 'Training, Fortschritt und Ziele. Koppelt Makros und Energiebedarf mit Mealprep.',
  mealprep: 'Rezepte, Wochenplan und Makros. Was dem Plan im Lager fehlt, landet in der Einkaufsliste.',
  schach:
    'Schach gegen Stockfish, auf dem Telefon auch ohne Netz. Online-Partien, Profil und Chat mit dem Schach-Konto im Heimnetz.',
  lager: 'Haushaltsinventar mit FIFO, Mindestbestand und Barcode.',
};

/**
 * Kennung im App-Katalog -> Name des Release-Artefakts.
 *
 * ⚠️ Es gibt genau eine Abweichung, und sie ist eine Falle: die App heisst im
 * Katalog `calendar` (weil der Heim-Vhost so heisst), das Gradle-Modul und
 * damit `kalender.json` im Volume heissen `kalender`. Ohne diese Zuordnung
 * bliebe die ausgelieferte Kalender-APK unsichtbar, und zwar wortlos -- der
 * genaue Fehler, den die Seite 2026-08 schon einmal hatte.
 *
 * Dass die Zuordnung vollstaendig ist, prueft `scripts/downloads-abgleich.py`
 * gegen das Volume: ein Manifest ohne Karte ist dort ein Befund.
 */
const RELEASE_NAME: Record<string, string> = { calendar: 'kalender' };

/** Name, unter dem die Artefakte dieser App im Downloads-Volume liegen. */
export function releaseNameFuer(id: string): string {
  return RELEASE_NAME[id] ?? id;
}

/**
 * Downloads, die keine App im Katalog sind und deshalb nicht in `apps.ts`
 * gehoeren (der speist auch den App-Wechsler im Web, und dort hat ein
 * Android-Startbildschirm nichts zu suchen).
 *
 * `downloads-abgleich.py` liest die `release`-Namen aus diesem Block; wer
 * ihn umbenennt, muss das Skript mitziehen, sonst meldet es das Manifest als
 * unsichtbar.
 */
const NUR_DOWNLOAD: AppDownload[] = [
  {
    id: 'launcher',
    release: 'launcher',
    name: 'Saganta Launcher',
    description:
      'Der Startbildschirm für Android: Uhr, alle Saganta-Apps als Kacheln, alle übrigen Apps mit Suche und ein Dock. Der Launcher des Herstellers bleibt installiert.',
    icon: 'layout-grid',
    web: '',
    plattformen: ['android'],
  },
  {
    // Eigenes Spiel (Godot, Repo games/spaceclone), keine Web-App und deshalb
    // nicht in apps.ts. Die PC-Fassungen liegen im Gitea-Release des Repos,
    // die Ablage hier gibt nur APKs und Arch-Pakete heraus.
    id: 'spaceclone',
    release: 'spaceclone',
    name: 'Spaceclone',
    description:
      'Raketen aus Teilen bauen, starten, Stufen abwerfen und in die Umlaufbahn um Aurel fliegen. Läuft ganz ohne Netz.',
    icon: 'rocket',
    web: '',
    plattformen: ['android'],
  },
];

/**
 * Die Apps der Download-Seite im Raum des aufrufenden Hosts.
 *
 * `shell` faellt heraus: die Uebersicht ist die Seite selbst, kein Download.
 */
export function downloadsFuer(host: string | null | undefined): AppDownload[] {
  return appsFuer(host)
    .filter((app: SagantaApp) => app.id !== 'shell')
    .map((app: SagantaApp) => ({
      id: app.id,
      release: releaseNameFuer(app.id),
      name: app.name,
      description: ZUSATZTEXT[app.id] ?? app.description,
      icon: app.icon,
      web: appUrl(app, host),
    }))
    .concat(NUR_DOWNLOAD);
}
