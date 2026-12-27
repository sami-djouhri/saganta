
export const KATEGORIE_ANZAHL = 8;

/**
 * Dieselben Toene als Hex, fuer Stellen, die einen festen Wert brauchen
 * (gespeicherte Farben, `<input type=color>`, HEX-Pruefungen). Ein Test haelt
 * sie gegen `--dunkel-kat-*` in theme.css.
 */
export const KATEGORIE_HEX = ['#7AA2FF', '#E0956B', '#4FD1C5', '#F178C8', '#B5C76A', '#B48CFF', '#6CC6F0', '#FF8FA3'] as const;

/**
 * Gespeicherte Farben aus der Zeit vor den Kategorien (Notizbuecher hatten
 * sieben Tailwind-600-Toene, auf Warmem Schwarz zu dunkel) auf den naechsten
 * Kategorie-Ton. Nur fuer die Anzeige: der gespeicherte Wert bleibt, bis
 * jemand das Notizbuch neu einfaerbt. Gleiche Tabelle nativ in Kategorie.kt.
 */
const ALTE_FARBEN: Record<string, string> = {
  '#2563EB': KATEGORIE_HEX[0],
  '#D97706': KATEGORIE_HEX[1],
  '#059669': KATEGORIE_HEX[2],
  '#64748B': KATEGORIE_HEX[4],
  '#7C3AED': KATEGORIE_HEX[5],
  '#0891B2': KATEGORIE_HEX[6],
  '#DC2626': KATEGORIE_HEX[7],
};

/** Gespeicherte Hex-Farbe in der Hausfassung; Unbekanntes bleibt, wie es kam. */
export function hausfarbe(hex: string): string {
  return ALTE_FARBEN[hex.trim().toUpperCase()] ?? hex;
}

/**
 * Farbe eines Inhalts (Projekt, Bereich, Gruppe): eine gespeicherte Farbe
 * gewinnt (in der Hausfassung), sonst die Kategorie aus dem Namen.
 */
export function inhaltsfarbe(name: string, gespeichert?: string | null): string {
  return gespeichert ? hausfarbe(gespeichert) : kategorieFarbe(kategorie(name));
}

/** Namen der Toene in Vergabe-Reihenfolge, fuer Auswahllisten. */
export const KATEGORIE_NAMEN = ['Blau', 'Kupfer', 'Türkis', 'Magenta', 'Salbei', 'Violett', 'Himmel', 'Rosa'] as const;

/** 1..8 aus einem Namen. Leerer Name ergibt 1. */
export function kategorie(name: string): number {
  let h = 0;
  for (const z of name.trim().toLowerCase()) h = (Math.imul(h, 31) + (z.codePointAt(0) ?? 0)) >>> 0;
  return (h % KATEGORIE_ANZAHL) + 1;
}

/** Ton als CSS-Farbe, optional mit Deckkraft. `n` ausserhalb 1..8 wird umgebrochen. */
export function kategorieFarbe(n: number, alpha?: number): string {
  const k = ((((Math.round(n) - 1) % KATEGORIE_ANZAHL) + KATEGORIE_ANZAHL) % KATEGORIE_ANZAHL) + 1;
  return alpha === undefined ? `rgb(var(--saganta-kat-${k}))` : `rgb(var(--saganta-kat-${k}) / ${alpha})`;
}

/**
 * Inline-Stil fuer Marke oder Pille: Text im Ton, Flaeche und Rand daraus mit
 * Alpha. Fuer Stellen, an denen die Klasse erst zur Laufzeit feststeht und
 * Tailwind sie deshalb nicht erzeugen wuerde.
 */
export function kategorieStil(nameOderNummer: string | number): string {
  const n = typeof nameOderNummer === 'number' ? nameOderNummer : kategorie(nameOderNummer);
  return `color: ${kategorieFarbe(n)}; background: ${kategorieFarbe(n, 0.14)}; border-color: ${kategorieFarbe(n, 0.4)};`;
}
