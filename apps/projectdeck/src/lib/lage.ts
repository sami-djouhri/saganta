// Rechnungen fuer die Startseite, gleich wie in der App (feature-projectdeck
// LageLogik.kt, seit 0.19.0). Wer hier etwas aendert, zieht die App nach.

/** Arten, die ueberfaellig werden koennen; Termine und Eingeplantes gehen nur vorbei. */
export const FRISTARTEN: ReadonlySet<string> = new Set(['frist', 'meilenstein', 'projektfrist', 'durchsicht']);

/** Tage seit 1970 fuer `YYYY-MM-DD` (auch mit Uhrzeit dahinter), sonst `null`. */
export function epochenTag(iso: string | null | undefined): number | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? '');
  if (!m) return null;
  const [, j, mo, t] = m.map(Number) as [number, number, number, number];
  return Math.floor(Date.UTC(j, mo - 1, t) / 86_400_000);
}

export function tagKurz(iso: string): string {
  const t = epochenTag(iso);
  if (t == null) return iso;
  const d = new Date(t * 86_400_000);
  const wt = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa'][d.getUTCDay()];
  const zwei = (n: number) => String(n).padStart(2, '0');
  return `${wt} ${zwei(d.getUTCDate())}.${zwei(d.getUTCMonth() + 1)}.`;
}

/**
 * „Diese Woche": ueberfaellige Fristen und alles von heute bis `tage` Tage
 * voraus. Vergangene Termine fallen weg, sie sind auf Start kein Thema mehr.
 */
export function dieseWoche<T extends { datum: string; art: string }>(eintraege: T[], heute: string, tage = 7): T[] {
  const h = epochenTag(heute);
  if (h == null) return eintraege;
  return eintraege.filter((e) => {
    const tag = epochenTag(e.datum);
    if (tag == null) return false;
    return tag < h ? FRISTARTEN.has(e.art) : tag <= h + tage;
  });
}

/** „heute", „gestern", „vor 3 Tagen", ab 14 Tagen das Datum; `null` ohne Wert. */
export function bewegtText(iso: string | null | undefined, heute: string): string | null {
  if (!iso) return null;
  const t = epochenTag(iso);
  if (t == null) return null;
  const h = epochenTag(heute);
  if (h == null) return tagKurz(iso);
  const d = h - t;
  if (d === 0) return 'heute';
  if (d === 1) return 'gestern';
  if (d >= 2 && d <= 13) return `vor ${d} Tagen`;
  return tagKurz(iso);
}

export function wannText(iso: string, heute: string): string {
  const t = epochenTag(iso);
  if (t == null) return iso;
  const h = epochenTag(heute);
  if (h == null) return tagKurz(iso);
  if (t === h) return 'heute';
  if (t === h + 1) return 'morgen';
  return tagKurz(iso);
}
