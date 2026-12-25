
export interface IstBlock {
  start: string;
  ende: string;
  minuten: number;
  art: string;
  art_name?: string | null;
  quelle: string;
  taetigkeit?: string | null;
  titel?: string | null;
  habit_id?: string | null;
  habit_name?: string | null;
  /** `handy` (zusammengefasste Bildschirmzeit) oder `taetigkeit` (Melder, Timer). */
  spur?: string | null;
  /** Bei `handy`: welche Apps darin lagen, groesste zuerst. */
  anteile?: { titel: string; art: string; minuten: number; habit_name?: string | null }[] | null;
}

export type Spur = 'handy' | 'taetigkeit';

export interface IstStreifen {
  von: number; // Minute des Tages
  bis: number;
  titel: string;
  art: string;
  minuten: number;
  ziel: boolean;
  spur: Spur;
  /** Anteile als Text fuer den Tooltip, leer ausser beim Handy. */
  detail: string;
}

export function spurVon(b: IstBlock): Spur {
  if (b.spur === 'handy' || b.spur === 'taetigkeit') return b.spur;
  return b.quelle === 'handy' ? 'handy' : 'taetigkeit';
}

/**
 * Wo ein Streifen liegt, in Spurbreiten vom rechten Rand: Handy ganz außen,
 * Tätigkeiten daneben. Zwei Spuren statt einer, weil YouTube am Handy während
 * eines Spiels am Laptop kein Widerspruch ist und übereinander gezeichnet der
 * eine den anderen verdeckte.
 */
export function spurLage(st: IstStreifen, tag: IstStreifen[]): { index: number; anzahl: number } {
  const handy = tag.some((s) => s.spur === 'handy');
  return { index: st.spur === 'handy' || !handy ? 0 : 1, anzahl: spurAnzahl(tag) };
}

/** Wie viele Spuren ein Tag braucht (0, 1 oder 2). */
export function spurAnzahl(tag: IstStreifen[]): number {
  return new Set(tag.map((s) => s.spur)).size;
}

function anteilText(b: IstBlock): string {
  return (b.anteile ?? [])
    .filter((a) => a.minuten > 0)
    .slice(0, 4)
    .map((a) => `${a.habit_name ?? a.titel} ${a.minuten} min`)
    .join(', ');
}

function minute(text: string): number | null {
  const m = /T(\d{2}):(\d{2})/.exec(text);
  return m ? Number(m[1]) * 60 + Number(m[2]) : null;
}

function tagPlus(tag: string, n: number): string {
  const d = new Date(`${tag}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

/** Anzeigename: das Ziel zuerst, die App in Klammern („Sprachen (Duolingo)“). */
export function istTitel(b: IstBlock): string {
  if (b.habit_name) return b.titel && b.titel !== b.habit_name ? `${b.habit_name} (${b.titel})` : b.habit_name;
  return b.titel || b.art_name || b.art;
}

/** Blöcke je Tag, an Mitternacht geteilt; Unlesbares fällt weg. */
export function istJeTag(bloecke: IstBlock[], tage: string[]): Map<string, IstStreifen[]> {
  const gesucht = new Set(tage);
  const aus = new Map<string, IstStreifen[]>();
  for (const b of bloecke) {
    const vonTag = b.start.slice(0, 10);
    const bisTag = b.ende.slice(0, 10);
    const v = minute(b.start);
    const e = minute(b.ende);
    if (v === null || e === null || bisTag < vonTag || (bisTag === vonTag && e <= v)) continue;
    for (let tag = vonTag, i = 0; tag <= bisTag && i < 3; tag = tagPlus(tag, 1), i++) {
      const anfang = tag === vonTag ? v : 0;
      const ende = tag === bisTag ? e : 24 * 60;
      if (ende <= anfang || !gesucht.has(tag)) continue;
      const liste = aus.get(tag) ?? [];
      liste.push({
        von: anfang, bis: ende, titel: istTitel(b), art: b.art, minuten: b.minuten,
        ziel: !!b.habit_id, spur: spurVon(b), detail: anteilText(b),
      });
      aus.set(tag, liste);
    }
  }
  for (const liste of aus.values()) liste.sort((a, b) => a.von - b.von);
  return aus;
}

export const IST_FRUEH = 5 * 60;

export function istFenster(startMin: number, endMin: number, streifen: Iterable<IstStreifen>): { startMin: number; endMin: number } {
  for (const st of streifen) {
    if (st.bis > IST_FRUEH) startMin = Math.min(startMin, Math.max(IST_FRUEH, Math.floor(st.von / 60) * 60));
    endMin = Math.max(endMin, Math.ceil(st.bis / 60) * 60);
  }
  return { startMin, endMin };
}

/** Sichtbarer Teil eines Streifens ab `startMin`; liegt er ganz davor, eine Marke am oberen Rand. */
export function istSicht(st: IstStreifen, startMin: number): { von: number; bis: number; davor: boolean } {
  if (st.bis <= startMin) return { von: startMin, bis: startMin, davor: true };
  return { von: Math.max(st.von, startMin), bis: st.bis, davor: false };
}

/** Farbe der Spur: Ziel grün, Spielen blau, Handy gelb, sonst gedämpft. */
export function istFarbe(s: IstStreifen): string {
  if (s.ziel || s.art === 'lernen') return 'var(--color-erfolg)';
  if (s.art === 'spiel') return 'var(--color-info)';
  if (s.art === 'handy') return 'var(--color-warnung)';
  return 'var(--color-kupfer)';
}

export function handyJeTag(bloecke: IstBlock[], tage: string[]): Map<string, number> {
  const gesucht = new Set(tage);
  const aus = new Map<string, number>();
  for (const b of bloecke) {
    if (spurVon(b) !== 'handy') continue;
    const vonTag = b.start.slice(0, 10);
    const bisTag = b.ende.slice(0, 10);
    const v = minute(b.start);
    const e = minute(b.ende);
    if (v === null || e === null || bisTag < vonTag) continue;
    const teile: [string, number][] = [];
    for (let tag = vonTag, i = 0; tag <= bisTag && i < 3; tag = tagPlus(tag, 1), i++) {
      const anfang = tag === vonTag ? v : 0;
      const ende = tag === bisTag ? e : 24 * 60;
      if (ende > anfang) teile.push([tag, ende - anfang]);
    }
    const spanne = teile.reduce((s, [, m]) => s + m, 0);
    if (spanne <= 0) continue;
    for (const [tag, m] of teile) {
      if (!gesucht.has(tag)) continue;
      aus.set(tag, (aus.get(tag) ?? 0) + (b.minuten * m) / spanne);
    }
  }
  for (const [tag, m] of aus) aus.set(tag, Math.round(m));
  return aus;
}

/** „6 h 10“ oder „45 min“, kurz genug für den Tageskopf. */
export function dauerKurz(minuten: number): string {
  if (minuten < 60) return `${minuten} min`;
  const h = Math.floor(minuten / 60);
  const m = minuten % 60;
  return m ? `${h} h ${String(m).padStart(2, '0')}` : `${h} h`;
}
