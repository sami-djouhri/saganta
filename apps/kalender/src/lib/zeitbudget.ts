
/** Eine Gewohnheit in der Antwort des Dienstes. */
export interface ZeitbudgetZeile {
  habit_id: string;
  name: string;
  farbe?: string | null;
  wunsch_minuten: number;
  zuteilung_minuten?: number;
  /** Was wirklich in der Woche liegt, samt Fuellung freier Tage. */
  geplant_minuten: number;
  sitzung_minuten: number;
  sitzung_eingestellt: number;
  sitzung_gemessen: boolean;
  /** Ruht die ganze Woche in einer Fokusphase. */
  ruht?: boolean;
  /** Fuellt in einer Fokusphase die freien Tage zuerst. */
  fuellt?: boolean;
}

export interface ZeitbudgetAntwort {
  woche: string;
  frei_minuten: number;
  verplant_minuten?: number;
  gewohnheiten: ZeitbudgetZeile[];
  warnungen: string[];
  schlaf_minuten: number;
  fuellgrad: number;
  freie_tage: string[];
}

/** Was die Regler geaendert haben; Speichern und Vorschau schicken genau das. */
export interface ZeitbudgetAenderung {
  wuensche: Record<string, number>;
  laengen: Record<string, number>;
  schlaf_minuten: number | null;
  fuellgrad: number | null;
}

export interface ZeitbudgetAnfrage {
  woche?: string;
  wuensche: Record<string, number>;
  laengen: Record<string, number>;
  schlaf_minuten?: number;
  fuellgrad?: number;
}

/** Grenzen wie im kalender-bff (`ZeitbudgetIn`) und in den App-Reglern. */
export const GRENZEN = {
  schlaf: { von: 360, bis: 600, schritt: 15 },
  fuellgrad: { von: 0, bis: 100, schritt: 10 },
  laenge: { von: 15, bis: 120, schritt: 5 },
  wunsch: { von: 0, schritt: 15 },
} as const;

const DATUM = /^\d{4}-\d{2}-\d{2}$/;
/** Eine Woche hat 10080 Minuten; mehr Wunsch ist ein Tippfehler. */
const WUNSCH_MAX = 10080;

export function leereAenderung(): ZeitbudgetAenderung {
  return { wuensche: {}, laengen: {}, schlaf_minuten: null, fuellgrad: null };
}

export function geaendert(a: ZeitbudgetAenderung): boolean {
  return (
    Object.keys(a.wuensche).length > 0 ||
    Object.keys(a.laengen).length > 0 ||
    a.schlaf_minuten !== null ||
    a.fuellgrad !== null
  );
}

/** Rumpf fuer Vorschau und Speichern; die Woche ist die des gespeicherten Stands. */
export function anfrage(woche: string | null | undefined, a: ZeitbudgetAenderung): ZeitbudgetAnfrage {
  const r: ZeitbudgetAnfrage = { wuensche: { ...a.wuensche }, laengen: { ...a.laengen } };
  if (woche && DATUM.test(woche)) r.woche = woche;
  if (a.schlaf_minuten !== null) r.schlaf_minuten = a.schlaf_minuten;
  if (a.fuellgrad !== null) r.fuellgrad = a.fuellgrad;
  return r;
}

function ganzImBereich(x: unknown, von: number, bis: number): x is number {
  return typeof x === 'number' && Number.isInteger(x) && x >= von && x <= bis;
}

function zuordnung(
  roh: unknown,
  von: number,
  bis: number,
): Record<string, number> | null {
  if (roh === undefined) return {};
  if (typeof roh !== 'object' || roh === null || Array.isArray(roh)) return null;
  const aus: Record<string, number> = {};
  for (const [id, wert] of Object.entries(roh)) {
    if (!id || id.length > 36 || !ganzImBereich(wert, von, bis)) return null;
    aus[id] = wert;
  }
  return aus;
}

/**
 * Prueft einen Rumpf aus dem Browser, bevor er an den kalender-bff geht.
 * Liefert den bereinigten Rumpf oder eine Meldung.
 */
export function pruefeAnfrage(roh: unknown): { anfrage: ZeitbudgetAnfrage } | { fehler: string } {
  if (typeof roh !== 'object' || roh === null || Array.isArray(roh)) return { fehler: 'Rumpf fehlt.' };
  const o = roh as Record<string, unknown>;
  const wuensche = zuordnung(o.wuensche, 0, WUNSCH_MAX);
  if (!wuensche) return { fehler: 'Wochenwunsch ungültig.' };
  const laengen = zuordnung(o.laengen, GRENZEN.laenge.von, 480);
  if (!laengen) return { fehler: 'Sitzungslänge ungültig.' };
  const r: ZeitbudgetAnfrage = { wuensche, laengen };
  if (o.woche !== undefined) {
    if (typeof o.woche !== 'string' || !DATUM.test(o.woche)) return { fehler: 'Woche ungültig.' };
    r.woche = o.woche;
  }
  if (o.schlaf_minuten !== undefined) {
    if (!ganzImBereich(o.schlaf_minuten, GRENZEN.schlaf.von, GRENZEN.schlaf.bis)) return { fehler: 'Schlaf zwischen 6 und 10 Stunden.' };
    r.schlaf_minuten = o.schlaf_minuten;
  }
  if (o.fuellgrad !== undefined) {
    if (!ganzImBereich(o.fuellgrad, GRENZEN.fuellgrad.von, GRENZEN.fuellgrad.bis)) return { fehler: 'Füllgrad zwischen 0 und 100 %.' };
    r.fuellgrad = o.fuellgrad;
  }
  return { anfrage: r };
}

/** Nimmt nur eine lesbare Antwort des Dienstes, sonst `null`. */
export function alsZeitbudget(roh: unknown): ZeitbudgetAntwort | null {
  if (typeof roh !== 'object' || roh === null) return null;
  const o = roh as Partial<ZeitbudgetAntwort>;
  if (!Array.isArray(o.gewohnheiten)) return null;
  return {
    woche: typeof o.woche === 'string' ? o.woche : '',
    frei_minuten: Number(o.frei_minuten) || 0,
    verplant_minuten: Number(o.verplant_minuten) || 0,
    gewohnheiten: o.gewohnheiten.filter((g) => g && typeof g.habit_id === 'string'),
    warnungen: Array.isArray(o.warnungen) ? o.warnungen.filter((w) => typeof w === 'string') : [],
    schlaf_minuten: Number(o.schlaf_minuten) || 480,
    fuellgrad: typeof o.fuellgrad === 'number' ? o.fuellgrad : 70,
    freie_tage: Array.isArray(o.freie_tage) ? o.freie_tage.filter((t) => typeof t === 'string') : [],
  };
}

/** „1:45 h“, „25 min“ unter einer Stunde (wie die App). */
export function stunden(minuten: number): string {
  const m = Math.max(0, Math.round(minuten));
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')} h`;
}

/** Oberes Ende des Wochenreglers: mindestens 10 h, sonst der Wunsch auf die Stunde gerundet. */
export function wunschMax(wunsch: number): number {
  return Math.max(600, Math.ceil(wunsch / 60) * 60);
}

/** Summe der Wuensche: ruhende Gewohnheiten zaehlen nicht, ausser sie fuellen freie Tage. */
export function wunschSumme(zeilen: ZeitbudgetZeile[]): number {
  return zeilen.filter((z) => !z.ruht || z.fuellt).reduce((s, z) => s + z.wunsch_minuten, 0);
}

export function geplantSumme(zeilen: ZeitbudgetZeile[]): number {
  return zeilen.reduce((s, z) => s + z.geplant_minuten, 0);
}

/** Klartext zu den Warnungen des Dienstes, unbekannte fallen weg, doppelte auch. */
export function warnungTexte(codes: string[]): string[] {
  const texte = codes
    .map((c): string | null => {
      if (c === 'rest_gekuerzt') return 'Nicht alles passt in die freie Zeit: die übrigen Gewohnheiten wurden anteilig gekürzt.';
      if (c.startsWith('lernziel:')) return 'Ein Prüfungsziel ist in dieser Woche nicht ganz zu schaffen.';
      return null;
    })
    .filter((t): t is string => t !== null);
  return [...new Set(texte)];
}

const WOCHENTAG = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa'];

/** „Mo 21.“ aus einem ISO-Datum. */
export function tagKurz(iso: string): string {
  if (!DATUM.test(iso)) return iso;
  const d = new Date(`${iso}T12:00:00Z`);
  return `${WOCHENTAG[d.getUTCDay()]} ${d.getUTCDate()}.`;
}
