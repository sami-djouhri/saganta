export interface Rueckfrage {
  session_id: string;
  habit_id: string;
  habit_name: string;
  /** Berliner Wanduhr ohne Zone, `YYYY-MM-DDTHH:MM`. */
  start: string;
  ende: string;
  minuten: number;
  wahrscheinlichkeit: number;
  grund: string;
  stoerer: { titel: string; minuten: number }[];
  vorschlag_minuten: number;
}

const TAGE = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa'];

function utcTag(iso: string, versatz: number): Date {
  const d = new Date(`${iso.slice(0, 10)}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + versatz);
  return d;
}

/**
 * „gestern 20:30–21:07" bzw. „Mi 20:30–21:07". Rein aus den Zeichenketten,
 * ohne Zonenrechnung: die Werte sind schon Wanduhr.
 */
export function zeitraumText(f: Pick<Rueckfrage, 'start' | 'ende'>, heute: string): string {
  const tag = f.start.slice(0, 10);
  const uhr = `${f.start.slice(11, 16)}–${f.ende.slice(11, 16)}`;
  if (tag === heute) return `heute ${uhr}`;
  const gestern = utcTag(heute, -1).toISOString().slice(0, 10);
  if (tag === gestern) return `gestern ${uhr}`;
  return `${TAGE[utcTag(tag, 0).getUTCDay()]} ${uhr}`;
}

/** Eine Minutenzahl fuer „teilweise", auf das Fenster begrenzt. */
export function teilMinuten(eingabe: number, f: Pick<Rueckfrage, 'minuten'>): number | null {
  if (!Number.isFinite(eingabe)) return null;
  const m = Math.round(eingabe);
  return m >= 1 && m <= f.minuten ? m : null;
}
