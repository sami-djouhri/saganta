export type SagantaRaum = string;

export interface SagantaApp {
  id: string;
  name: string;
  description: string;
  icon: string;
  /**
   * Subdomain im öffentlichen Raum. Leer = Wurzel der Domain (die Shell liegt
   * auf `saganta.de` selbst, nicht auf `shell.saganta.de`).
   */
  sub: string;
  /**
   * Abweichende Subdomain im Heim-Raum. Nur dort gesetzt, wo die Namen
   * auseinanderlaufen.
   *
   * ⚠️ Der Kalender ist der eine echte Fall: öffentlich `kalender.saganta.de`,
   * im Heimnetz `calendar.home.arpa`. Ein Vertipper trifft dort den
   * `default_server` des tardis und landet auf einer fremden Anmeldemaske,
   * was wie ein Rechteproblem aussieht. Der Unterschied ist deshalb hier
   * hinterlegt statt in jedem Aufrufer.
   */
  subHeim?: string;
  /**
   * App existiert nur im Heim-Raum (bewusst nicht im Tunnel). Im öffentlichen
   * Raum wird sie ausgeblendet, statt einen toten Eintrag zu zeigen.
   */
  nurHeim?: boolean;
  /**
   * Signaturlinie der App: das Muster des 2-px-Bandes unter der Kopfleiste.
   *
   * Warum ein Muster und keine Farbe. Die Suite soll sich als EINE Anwendung
   * anfuehlen und trotzdem erkennen lassen, wo man ist. Eine Hausfarbe je App
   * waere der naheliegende Weg und der falsche: im Saganta-Farbsystem traegt
   * Buntfarbe Bedeutung (Erfolg, Hinweis, Warnung, Fehler), und eine neunte,
   * zehnte Marke daneben nimmt genau dieser Bedeutung die Eindeutigkeit. Ein
   * Strichrhythmus konkurriert mit nichts, bleibt im Hochkontrast-Theme
   * erhalten und ist auch dann noch da, wenn jemand Farben nicht unterscheidet.
   *
   * Der Rhythmus kommt aus der Sache: der Kalender bekommt Taktstriche, die
   * Aufgaben eine Haekchenreihe, die Notizen die enge Linierung von Papier,
   * die Post eine Perforation wie ein Briefmarkenrand, das Tagebuch eine
   * unterbrochene Punktreihe. Gezeichnet wird in `currentColor`, gesetzt wird
   * `--color-border-stark`; das Band traegt damit in jedem Theme.
   */
  signatur: string;
  tags: ('core' | 'productivity' | 'admin')[];
}

/** Durchgehende Linie: die Vorgabe, wenn eine App keine eigene Signatur hat. */
export const SIGNATUR_DURCHGEHEND = 'linear-gradient(currentColor, currentColor)';

/** Signaturmuster einer App-Kennung, mit Rueckfall auf die durchgehende Linie. */
export function signaturFuer(id: string | undefined): string {
  if (!id) return SIGNATUR_DURCHGEHEND;
  return SAGANTA_APPS.find((a) => a.id === id)?.signatur ?? SIGNATUR_DURCHGEHEND;
}

/** Der öffentliche Raum. Rückfall, solange kein Host bekannt ist. */
export const STANDARD_RAUM = 'saganta.de';

/** Die Shell im öffentlichen Raum. Rückfall für Aufrufer ohne Host-Kenntnis. */
export const SHELL_URL = `https://${STANDARD_RAUM}`;

export const SAGANTA_APPS: SagantaApp[] = [
  {
    id: 'shell',
    name: 'Übersicht',
    description: 'Launchpad: alle Apps auf einen Blick.',
    sub: '',
    subHeim: 'shell',
    icon: 'layout-grid',
    // Durchgehend: die Uebersicht ist der Grund, auf dem alles liegt.
    signatur: SIGNATUR_DURCHGEHEND,
    tags: ['core'],
  },
  {
    id: 'calendar',
    name: 'Kalender',
    description: 'Termine, Tagestypen, Gewohnheiten.',
    sub: 'kalender',
    subHeim: 'calendar',
    icon: 'calendar',
    // Duennes Taktzeichen im weiten Abstand, das Raster einer Woche.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 2px, transparent 2px 13px)',
    tags: ['core', 'productivity'],
  },
  {
    id: 'aufgaben',
    name: 'Aufgaben',
    description: 'Aufgaben, Tagesziele und der geplante Tag. Verknüpft mit Projekten und Notizen.',
    sub: 'aufgaben',
    nurHeim: true,
    icon: 'list-todo',
    // Gleich lange Striche mit gleich langer Luecke, eine Liste Punkt fuer Punkt.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 7px, transparent 7px 12px)',
    tags: ['core', 'productivity'],
  },
  {
    id: 'kontakte',
    name: 'Kontakte',
    description: 'Menschen mit Telefon, Mail, Adresse, Geburtstag und Jahrestagen. Verknüpft mit Terminen und Notizen.',
    sub: 'kontakte',
    nurHeim: true,
    icon: 'users',
    // Zwei Punkte, eine Luecke: Menschen nebeneinander.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 3px, transparent 3px 5px, currentColor 5px 8px, transparent 8px 16px)',
    tags: ['core', 'productivity'],
  },
  {
    id: 'notizen',
    name: 'Notizen',
    description: 'Notizbücher, Anhänge, geteilte Notizen.',
    sub: 'notizen',
    nurHeim: true,
    icon: 'file-text',
    // Fast durchgehend, nur leicht unterbrochen: die Linierung von Papier.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 15px, transparent 15px 18px)',
    tags: ['core', 'productivity'],
  },
  {
    id: 'post',
    name: 'Post',
    description: 'E-Mails und Briefe in einer Inbox. Konten, Briefkasten, Verträge und Fristen.',
    sub: 'post',
    icon: 'inbox',
    // Dichteste Lochung, der Rand einer Briefmarke.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 2px, transparent 2px 5px)',
    tags: ['core', 'productivity'],
  },
  {
    id: 'news',
    name: 'News',
    description: 'Nachrichtenquellen und das persönliche Briefing.',
    sub: 'news',
    icon: 'newspaper',
    // Lange Balken mit weiter Luecke, die Spaltenlinie einer Zeitung.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 30px, transparent 30px 40px)',
    tags: ['core'],
  },
  {
    id: 'projectdeck',
    name: 'ProjectDeck',
    description: 'Projekte, Entscheidungen, Portfolio.',
    sub: 'projectdeck',
    nurHeim: true,
    icon: 'layout-dashboard',
    // Lang, dann kurz: eine Zeitachse mit Zwischenmarken.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 20px, transparent 20px 26px, currentColor 26px 29px, transparent 29px 35px)',
    tags: ['core', 'productivity'],
  },
  {
    id: 'tagebuch',
    name: 'Tagebuch',
    // Bewusst ohne Tunnel (`exposure: local_only`): ein Tagebuch soll nicht ohne
    // Not öffentlich stehen. Im öffentlichen Raum deshalb gar nicht erst zeigen.
    description: 'Tageseinträge, im Browser verschlüsselt. Nur im Heimnetz.',
    sub: 'tagebuch',
    nurHeim: true,
    icon: 'book',
    // Kaum etwas, weit auseinander: da steht etwas, aber nicht zu lesen.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 1px, transparent 1px 15px)',
    tags: ['core'],
  },
  {
    id: 'fitness',
    name: 'Fitness',
    description: 'Trainingspläne und erfasste Sätze.',
    sub: 'fitness',
    icon: 'dumbbell',
    // Ein langer Satz, eine kurze Wiederholung, dann Pause.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 16px, transparent 16px 20px, currentColor 20px 24px, transparent 24px 34px)',
    tags: ['productivity'],
  },
  {
    id: 'mealprep',
    name: 'MealPrep',
    description: 'Rezepte und Wochenplanung.',
    sub: 'mealprep',
    icon: 'utensils',
    // Zwei gleiche Portionen, dann Abstand bis zum naechsten Tag.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 5px, transparent 5px 8px, currentColor 8px 13px, transparent 13px 24px)',
    tags: ['productivity'],
  },
  {
    id: 'lager',
    name: 'Lager',
    description: 'Vorräte, Haushalt, Technik und Sachen.',
    sub: 'lager',
    icon: 'archive',
    // Gleich breite Faecher, gleich breite Zwischenraeume.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 11px, transparent 11px 22px)',
    tags: ['productivity'],
  },
  {
    id: 'einkaufsliste',
    name: 'Einkaufsliste',
    description: 'Was fehlt, von selbst aus Vorrat und Essensplan.',
    sub: 'einkaufsliste',
    nurHeim: true,
    icon: 'shopping-cart',
    // Kurze, ungleiche Striche wie Zeilen auf einem Zettel.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 14px, transparent 14px 18px, currentColor 18px 26px, transparent 26px 30px, currentColor 30px 34px, transparent 34px 44px)',
    tags: ['productivity'],
  },
  {
    id: 'finanzen',
    name: 'Finanzen',
    description: 'Konten, Prognose, Budgets und Depot.',
    sub: 'finanzen',
    nurHeim: true,
    icon: 'trending-up',
    // Zwei schmale Striche, dann Abstand: die Spaltenlinien eines Kassenbuchs.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 3px, transparent 3px 6px, currentColor 6px 9px, transparent 9px 22px)',
    tags: ['productivity'],
  },  // Die vier Hausdienste kamen am 2026-11-02 dazu (Plan "Apps vereinheitlichen",
  // Stufe 1.3): eigene Dienste, nur im Heimnetz, Kopf aus saganta-kopf.js.
  {
    id: 'medien',
    name: 'Medien',
    description: 'Filme, Serien, Bücher, Spiele und Musik: Bestand, Verkauf, Bewertung.',
    sub: 'medien',
    nurHeim: true,
    icon: 'library',
    // Ungleiche Ruecken nebeneinander, wie im Regal.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 3px, transparent 3px 5px, currentColor 5px 6px, transparent 6px 8px, currentColor 8px 12px, transparent 12px 22px)',
    tags: ['productivity'],
  },
  {
    id: 'wissen',
    name: 'Wissen',
    description: 'Eine Suche über das Offline-Wissen: Wiki, Bücher, Dokumente, Anleitungen.',
    sub: 'wissen',
    nurHeim: true,
    icon: 'lightbulb',
    // Spalten eines Lexikons: breit, schmal, Abstand.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 8px, transparent 8px 10px, currentColor 10px 12px, transparent 12px 20px)',
    tags: ['productivity'],
  },
  {
    id: 'bibliothek',
    name: 'Bibliothek',
    description: 'Die Hausbibliothek zum Lesen, mit Lesestand und Notizen.',
    sub: 'bibliothek',
    nurHeim: true,
    icon: 'book-open',
    // Lange und kurze Zeilen wie auf einer Buchseite.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 24px, transparent 24px 30px, currentColor 30px 40px, transparent 40px 46px)',
    tags: ['productivity'],
  },
  {
    id: 'karten',
    name: 'Karten',
    description: 'Offline-Karten mit Suche, Routen und Bus und Bahn.',
    sub: 'karten',
    nurHeim: true,
    icon: 'map',
    // Strich und Punkt wie eine Grenzlinie auf der Karte.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 12px, transparent 12px 16px, currentColor 16px 17px, transparent 17px 21px)',
    tags: ['productivity'],
  },
  {
    id: 'schach',
    name: 'Schach',
    description: 'Schach gegen Stockfish und gegen Menschen im Haus, mit Uhr und Sprache.',
    sub: 'schach',
    nurHeim: true,
    icon: 'chess-knight',
    // Feld, Lücke, Feld: eine Reihe des Brettes.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 8px, transparent 8px 16px)',
    tags: ['productivity'],
  },
  {
    id: 'walle',
    name: 'Wall-E',
    description: 'Suchziele, Funde und Preise für Hardware, eBay-Beobachtungsliste.',
    sub: 'walle',
    nurHeim: true,
    icon: 'target',
    // Kurze Zacken in festem Takt, wie die Ausschlaege einer Preiskurve.
    signatur: 'repeating-linear-gradient(90deg, currentColor 0 2px, transparent 2px 5px, currentColor 5px 11px, transparent 11px 14px)',
    tags: ['productivity'],
  },
];

/**
 * Der Raum eines Hosts: die letzten beiden Labels, also `home.arpa` aus
 * `notizen.home.arpa`.
 *
 * Bewusst rein syntaktisch und ohne Liste erlaubter Domänen. Der Wert wird nur
 * benutzt, um **eigene** Geschwister-Adressen zu bilden; er entscheidet nichts
 * über Vertrauen. Was Vertrauen betrifft (Cookie-Domain, erlaubtes `next`),
 * liegt in `packages/auth` und prüft dort gegen eine eigene Liste.
 *
 * Ein Host ohne Punkt (`localhost`) und ein leerer Wert ergeben `null`, der
 * Aufrufer fällt dann auf den öffentlichen Raum zurück.
 */
export function raumVon(host: string | null | undefined): SagantaRaum | null {
  if (!host) return null;
  // Port abschneiden, IPv6-Klammern entfernen.
  const name = host.replace(/^\[|\]$/g, '').replace(/:\d+$/, '').toLowerCase();
  // Eine nackte IP-Adresse hat keinen Raum: aus ihr lassen sich keine
  // Geschwister-Namen bilden, und ein zusammengesetzter Name wäre geraten.
  if (/^\d{1,3}(\.\d{1,3}){3}$/.test(name) || name.includes(':')) return null;
  const teile = name.split('.').filter(Boolean);
  if (teile.length < 2) return null;
  return teile.slice(-2).join('.');
}

/** Ist das der Heim-Raum? Dort gelten `subHeim` und `nurHeim`. */
export function istHeimRaum(raum: SagantaRaum | null | undefined): boolean {
  return !!raum && raum.endsWith('.home');
}

export function appUrl(app: SagantaApp, host?: string | null): string {
  const raum = raumVon(host) ?? STANDARD_RAUM;
  const sub = istHeimRaum(raum) ? (app.subHeim ?? app.sub) : app.sub;
  return sub ? `https://${sub}.${raum}` : `https://${raum}`;
}

/** Adresse einer App über ihre `id`. Unbekannte `id` ergibt die Shell. */
export function appUrlById(id: string, host?: string | null): string {
  const app = SAGANTA_APPS.find((a) => a.id === id);
  if (!app) {
    const raum = raumVon(host) ?? STANDARD_RAUM;
    return istHeimRaum(raum) ? `https://shell.${raum}` : `https://${raum}`;
  }
  return appUrl(app, host);
}

/**
 * Die Apps, die es im Raum dieses Hosts wirklich gibt.
 *
 * Ein Eintrag, hinter dem nichts steht, ist schlimmer als ein fehlender: er
 * sieht aus wie ein kaputter Dienst, und man sucht den Fehler an der falschen
 * Stelle.
 */
export function appsFuer(host?: string | null): SagantaApp[] {
  const heim = istHeimRaum(raumVon(host) ?? STANDARD_RAUM);
  return SAGANTA_APPS.filter((a) => heim || !a.nurHeim);
}

/** Command-Palette-Einträge für App-Navigation, aus dem geteilten Katalog.
 * Die aktive App wird ausgelassen (man springt nicht zu sich selbst). */
export interface AppCommand {
  id: string;
  label: string;
  hint?: string;
  run: () => void;
}

export function buildAppCommands(currentAppId?: string, host?: string | null): AppCommand[] {
  return [
    ...appsFuer(host)
      .filter((a) => a.id !== currentAppId)
      .map((a) => ({
        id: `app-${a.id}`,
        label: `Öffnen: ${a.name}`,
        hint: a.id === 'shell' ? 'Übersicht' : undefined,
        run: () => {
          window.location.href = appUrl(a, host);
        },
      })),
    {
      id: 'nav-downloads',
      label: 'Apps & Downloads',
      hint: 'Android',
      run: () => {
        window.location.href = `${appUrlById('shell', host)}/apps`;
      },
    },
  ];
}
