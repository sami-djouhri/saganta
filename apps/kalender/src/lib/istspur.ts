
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
}

export interface IstStreifen {
  von: number; // Minute des Tages
  bis: number;
  titel: string;
  art: string;
  minuten: number;
  ziel: boolean;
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
      liste.push({ von: anfang, bis: ende, titel: istTitel(b), art: b.art, minuten: b.minuten, ziel: !!b.habit_id });
      aus.set(tag, liste);
    }
  }
  for (const liste of aus.values()) liste.sort((a, b) => a.von - b.von);
  return aus;
}

/** Farbe der Spur: Ziel grün, Spielen blau, Handy gelb, sonst gedämpft. */
export function istFarbe(s: IstStreifen): string {
  if (s.ziel || s.art === 'lernen') return 'var(--color-erfolg)';
  if (s.art === 'spiel') return 'var(--color-info)';
  if (s.art === 'handy') return 'var(--color-warnung)';
  return 'var(--color-kupfer)';
}
