/** Eine Gewohnheit, wie der kalender-bff sie liefert (Seiten Gewohnheiten und Lernen). */
export interface Gewohnheit {
  id: string;
  name: string;
  color: string;
  category: string;
  target_hours_per_week: number;
  session_duration_minutes: number;
  weekday_start: string;
  weekday_end: string;
  weekend_start: string;
  weekend_end: string;
  active: boolean;
  learning_mode: boolean;
  focus_block_minutes: number;
  break_minutes: number;
  wunschzeit?: string | null;
  wunschzeit_gelernt?: string | null;
  anstrengung?: string | null;
  /** Was der Planer nimmt: eigener Wert oder aus Art und Kategorie vorbelegt. */
  anstrengung_wirksam?: string | null;
  nur_zuhause?: boolean;
}
