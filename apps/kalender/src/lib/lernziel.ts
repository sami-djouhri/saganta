export interface Lernziel {
  id: string;
  titel: string;
  pruefung: string | null;
  termin_offen: boolean;
  wochen_stunden: number | null;
  stunden_bedarf: number;
  stunden_vorher: number;
  gelernt_stunden: number;
  rest_stunden: number;
  pensum_stunden_woche: number;
  lerntage: number | null;
  machbar: boolean;
  fruehestens: string | null;
  /** >1: Pensum samt frueherer Ziele derselben Gewohnheit (Kette). */
  kette?: number;
  /** Was dieser Gewohnheit pro Woche frei bleibt. */
  kapazitaet_stunden_woche?: number | null;
  pensum_geplant_stunden_woche?: number;
  /** Einschaetzung der Lernplattform ueber die Habit-Quelle, oder null. */
  lernstand?: Lernstand | null;
  habit_id: string | null;
  erinnerung: boolean;
  erledigt: boolean;
  ergebnis: 'bestanden' | 'nicht_bestanden' | null;
}

export interface Lernstand {
  quelle: string;
  kurse: string[];
  reife_prozent: number | null;
  bestehensgrenze: number | null;
  rest_minuten: number | null;
  grund: string | null;
  stand: string | null;
  /** gelernt + geschaetzter Rest, als neuer Bedarf; null ohne Messwerte. */
  bedarf_vorschlag_stunden: number | null;
}

/** „Lernstufe sieht dich bei 40 % (Grenze 70): etwa 10 h fehlen noch.“ */
export function lernstandText(l: Lernstand): string {
  const reife = l.reife_prozent == null ? null : `${Math.round(l.reife_prozent)} %`;
  const grenze = l.bestehensgrenze == null ? '' : ` (Grenze ${Math.round(l.bestehensgrenze)})`;
  const kopf = reife ? `Lernstufe sieht dich bei ${reife}${grenze}` : 'Lernstufe meldet sich';
  if (l.grund === 'bestanden') return `${kopf}: über der Grenze.`;
  if (l.rest_minuten == null) return `${kopf}: noch zu wenig Messwerte für eine Schätzung.`;
  const stunden = Math.round((l.rest_minuten / 60) * 2) / 2;
  return `${kopf}: etwa ${String(stunden).replace('.', ',')} h fehlen noch.`;
}

export const ERINNERUNGEN: Record<string, string> = {
  '1': 'Jede Woche',
  '2': 'Alle zwei Wochen',
  '0': 'Keine',
};

const TAG = /^\d{4}-\d{2}-\d{2}$/;

function zahl(fd: FormData, feld: string): number | null {
  const roh = String(fd.get(feld) ?? '').trim();
  if (!roh) return null;
  const n = Number(roh.replace(',', '.'));
  return Number.isFinite(n) ? n : NaN;
}

/** Formular „Neue Prüfung“ zu Rumpf fuer POST /api/planung/lernziele. */
export function neuesZiel(fd: FormData): { daten: Record<string, unknown> } | { fehler: string } {
  const titel = String(fd.get('titel') ?? '').trim();
  if (!titel) return { fehler: 'Titel fehlt.' };
  if (titel.length > 200) return { fehler: 'Titel ist zu lang.' };
  const pruefung = String(fd.get('pruefung') ?? '').trim();
  if (pruefung && !TAG.test(pruefung)) return { fehler: 'Datum ungültig.' };
  const bedarf = zahl(fd, 'stunden_bedarf');
  if (!(bedarf !== null && bedarf > 0 && bedarf <= 2000)) return { fehler: 'Bedarf zwischen 0 und 2000 Stunden.' };
  const vorher = zahl(fd, 'stunden_vorher') ?? 0;
  if (!(vorher >= 0 && vorher <= 2000)) return { fehler: 'Schon gelernt: 0 bis 2000 Stunden.' };
  const daten: Record<string, unknown> = { titel, stunden_bedarf: bedarf, stunden_vorher: vorher };
  const habit = String(fd.get('habit_id') ?? '');
  if (habit) daten.habit_id = habit;
  if (pruefung) {
    daten.pruefung = pruefung;
  } else {
    const woche = zahl(fd, 'wochen_stunden');
    if (woche === null) return { fehler: 'Ohne Termin: Stunden pro Woche angeben.' };
    if (!(woche > 0 && woche <= 60)) return { fehler: 'Stunden pro Woche zwischen 0 und 60.' };
    daten.wochen_stunden = woche;
    const erinnerung = String(fd.get('erinnerung_wochen') ?? '1');
    if (!(erinnerung in ERINNERUNGEN)) return { fehler: 'Unbekannte Erinnerung.' };
    daten.erinnerung_wochen = Number(erinnerung);
  }
  return { daten };
}

/** Formular „Ändern“ zu Rumpf fuer PUT; leere Felder bleiben, wie sie sind. */
export function zielAendern(fd: FormData): { daten: Record<string, unknown> } | { fehler: string } {
  const daten: Record<string, unknown> = {};
  const titel = String(fd.get('titel') ?? '').trim();
  if (titel) daten.titel = titel.slice(0, 200);
  const pruefung = String(fd.get('pruefung') ?? '').trim();
  if (pruefung) {
    if (!TAG.test(pruefung)) return { fehler: 'Datum ungültig.' };
    daten.pruefung = pruefung;
  }
  for (const [feld, max, min0] of [
    ['stunden_bedarf', 2000, false],
    ['stunden_vorher', 2000, true],
    ['wochen_stunden', 60, false],
  ] as const) {
    const n = zahl(fd, feld);
    if (n === null) continue;
    if (!((min0 ? n >= 0 : n > 0) && n <= max)) return { fehler: `Wert ungültig: ${feld}.` };
    daten[feld] = n;
  }
  return { daten };
}

function datum(iso: string): Date {
  const [j = 0, m = 1, t = 1] = iso.split('-').map(Number);
  return new Date(j, m - 1, t);
}

export function terminText(z: Pick<Lernziel, 'pruefung'>, heute: Date = new Date()): string {
  if (!z.pruefung) return 'Termin folgt';
  const d = datum(z.pruefung);
  const text = d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
  const h = new Date(heute.getFullYear(), heute.getMonth(), heute.getDate());
  const tage = Math.round((d.getTime() - h.getTime()) / 86_400_000);
  if (tage < 0) return text;
  if (tage === 0) return `${text} · heute`;
  if (tage < 14) return `${text} · noch ${tage} ${tage === 1 ? 'Tag' : 'Tage'}`;
  return `${text} · noch ${Math.floor(tage / 7)} Wochen`;
}

/** Anteil gelernt in Prozent, fuer den Balken (0-100). */
export function anteil(z: Pick<Lernziel, 'gelernt_stunden' | 'stunden_bedarf'>): number {
  if (!(z.stunden_bedarf > 0)) return 0;
  return Math.max(0, Math.min(100, Math.round((z.gelernt_stunden / z.stunden_bedarf) * 100)));
}

/** Formular „Termin wieder offen“ zu Rumpf fuer PUT: Datum weg, festes Pensum, Erinnerung. */
export function terminZuruecknehmen(fd: FormData): { daten: Record<string, unknown> } | { fehler: string } {
  const woche = zahl(fd, 'wochen_stunden');
  if (woche === null) return { fehler: 'Ohne Termin: Stunden pro Woche angeben.' };
  if (!(woche > 0 && woche <= 60)) return { fehler: 'Stunden pro Woche zwischen 0 und 60.' };
  // Ohne Datum erinnert der Kalender immer ans Erfragen, darum hier kein „Keine“.
  const erinnerung = String(fd.get('erinnerung_wochen') ?? '1');
  if (erinnerung !== '1' && erinnerung !== '2') return { fehler: 'Unbekannte Erinnerung.' };
  return { daten: { termin_offen: true, wochen_stunden: woche, erinnerung_wochen: Number(erinnerung) } };
}
