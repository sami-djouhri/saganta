export interface Project {
  id: number;
  owner: string;
  slug: string;
  name: string;
  description: string | null;
  type: string;
  status: string;
  visibility: string;
  target_visibility: string | null;
  scheduling_mode: string;
  priority: number;
  /** hoch | mittel | niedrig, vom Dienst aus `priority` abgeleitet. */
  prioritaet: string;
  client_id: string | null;
  domain: string | null;
  repo_url: string | null;
  deployment_url: string | null;
  weekly_time_budget_minutes: number;
  minimum_weekly_minutes: number | null;
  maximum_weekly_minutes: number | null;
  next_action: string | null;
  /** Wichtigste offene, nicht wartende Aufgabe (Dienst, nie gespeichert). */
  naechste_aufgabe?: string | null;
  deadline_date: string | null;
  deadline_type: string | null;
  deadline_confidence: number | null;
  review_date: string | null;
  review_interval_days: number | null;
  sunset_date: string | null;
  public_target_date: string | null;
  maintenance_interval_days: number | null;
  energy_level_required: string | null;
  focus_level_required: string | null;
  can_auto_schedule: boolean;
  score: number | null;
  promised_scope: string | null;
  communication_notes: string | null;
  maintenance_mode: string | null;
  handover_status: string | null;
  last_reviewed_at: string | null;
  /** Nicht erledigte Aufgaben; die Listenroute zaehlt sie in einer Abfrage. */
  open_tasks?: number;
  /** Davon mit Prioritaet hoch. */
  open_high?: number;
  /** Davon mit Frist vor heute. */
  overdue_tasks?: number;
  /** In den letzten sieben Tagen erledigt. */
  done_7d?: number;
  eltern_ids?: number[];
  kinder_ids?: number[];
  created_at: string;
  updated_at: string;
}

/**
 * Eine Aufgabe aus dem Aufgaben-Dienst (`aufgaben-api`), durchgereicht ueber
 * `/api/projects/{id}/aufgaben`. Die Kennung ist eine UUID, keine Zahl:
 * seit dem Umzug (Nov. 2026) haelt das ProjectDeck keine eigene Kopie mehr.
 */
export interface Aufgabe {
  id: string;
  titel: string;
  notiz: string | null;
  prioritaet: 'hoch' | 'mittel' | 'niedrig';
  faellig: string | null;
  tag: string | null;
  start: string | null;
  ende: string | null;
  dauer_min: number | null;
  erledigt: boolean;
  erledigt_am: string | null;
  projekt: string | null;
  /** Zusaetzlich angeheftete Projekte (Slugs), neben dem Zuhause `projekt`. */
  weitere_projekte?: string[] | null;
  wartet: boolean;
  wartet_grund: string | null;
  wartet_bis: string | null;
  geaendert_am?: string | null;
}

/** Eine Zeile aus GET /api/aufgaben: die Aufgabe samt ihrem Projekt. */
export interface AufgabeUebersicht extends Aufgabe {
  project_id: number;
  project_name: string;
  project_status: string;
}

export interface Asset {
  id: number;
  project_id: number;
  type: string;
  label: string;
  value: string;
  url: string | null;
  visibility: string;
}

export interface Milestone {
  id: number;
  project_id: number;
  title: string;
  description: string | null;
  target_date: string | null;
  status: string;
}

export interface Review {
  id: number;
  project_id: number;
  review_date: string;
  decision: string;
  notes: string | null;
  next_action: string | null;
  new_status: string | null;
  new_priority: number | null;
  new_weekly_budget_minutes: number | null;
  created_at: string;
}

export interface ReadinessItem {
  done: boolean;
  note: string | null;
}
export interface Readiness {
  project_id: number;
  items: Record<string, ReadinessItem>;
  completed: number;
  total: number;
}

export interface DeadlineRisk {
  project_id: number;
  slug: string;
  name: string;
  deadline_date: string | null;
  deadline_type: string | null;
  days_until_deadline: number | null;
  total_remaining_minutes: number;
  available_scheduling_minutes: number | null;
  deadline_pressure: number | null;
  risk_level: string;
  has_schedulable_tasks: boolean;
  overdue_tasks: number;
  overdue_milestones: number;
  open_tasks_without_estimate: number;
}

export interface Finding {
  rule_id: string;
  severity: string;
  project_id: number;
  slug: string;
  name: string;
  message: string;
  bucket: string;
}

export interface Dashboard {
  week_iso: string;
  total_projects: number;
  live_projects: number;
  counts: Record<string, number>;
  tiles: Record<string, Project[]>;
  findings: Finding[];
}

export interface WeeklyFocus {
  id: number | null;
  owner: string;
  week_iso: string;
  project_ids: number[];
  maintenance_project_ids: number[];
}

export interface AISuggest {
  kind: string;
  source: string;
  summary: string;
  reasoning: string[];
  data: Record<string, unknown>;
}

/** Kurzform eines Projekts in Pfad, Eltern und Kacheln der Akte. */
export interface ProjektKurz {
  id: number;
  slug: string;
  name: string;
  status: string;
}

export interface UnterprojektKachel extends ProjektKurz {
  offen: number;
  hoch: number;
  ueberfaellig: number;
  erledigt_7: number;
  naechstes_datum: string | null;
  unterprojekte: number;
}

export interface NotizKurz {
  id: number;
  titel: string;
  ausschnitt: string;
  tags: string[];
  projekt?: string;
}

export interface AkteAufgabe extends Aufgabe {
  notizen: NotizKurz[];
}

export interface Zeitpunkt {
  art: 'termin' | 'frist' | 'meilenstein' | 'projektfrist' | 'durchsicht' | 'geplant';
  datum: string;
  uhrzeit: string | null;
  ende: string | null;
  titel: string;
  projekt: string;
  ref: string | null;
  ort?: string | null;
  prioritaet?: string | null;
}

export interface AkteKontakt {
  verweis_id: number;
  kontakt_id: string;
  rolle: string | null;
  projekt: string;
  projekt_name: string;
  name: string | null;
  telefon: string | null;
  email: string | null;
  fehlt: boolean;
  unbekannt: boolean;
}

export interface BudgetSumme {
  budget_cent: number | null;
  ausgaben_cent: number;
  einnahmen_cent: number;
  rest_cent: number | null;
  anzahl_buchungen: number;
}

export interface Akte {
  projekt: Project;
  pfad: ProjektKurz[];
  eltern: ProjektKurz[];
  kinder: UnterprojektKachel[];
  projekte: Record<string, { id: number; name: string }>;
  aufgaben: AkteAufgabe[];
  aufgaben_fehlen: boolean;
  zeitleiste: Zeitpunkt[];
  termine_fehlen: boolean;
  kontakte: AkteKontakt[];
  budget: {
    verfuegbar: boolean;
    gesamt: BudgetSumme | null;
    je: Record<string, BudgetSumme & { projekt: string }>;
    letzte: { datum: string; betrag_cent: number; text: string; kategorie: string | null }[];
  };
  notizen: NotizKurz[];
  notizen_fehlen: boolean;
}

/** Ein Kontakt aus Saganta Kontakte, fuer die Auswahl beim Anheften. */
export interface KontaktAuswahl {
  id: string;
  name: string;
  gruppe?: string | null;
}

export interface LogbuchEintrag {
  /** `l…` eigener Eintrag oder Vermerk, `r…` Durchsicht, `a…` erledigte Aufgabe. */
  id: string;
  art: 'eintrag' | 'angelegt' | 'status' | 'schritt' | 'budget' | 'meilenstein' | 'erledigt' | 'durchsicht' | string;
  datum: string;
  text: string | null;
  alt: string | null;
  neu: string | null;
  zeit: string | null;
  loeschbar: boolean;
  aufgabe?: string;
  dauer_min?: number | null;
}

export interface Logbuch {
  eintraege: LogbuchEintrag[];
  aufgaben_fehlen: boolean;
}

/** Zeit je Projekt samt Unterprojekten (`GET /api/projects/{id}/zeit`). */
export interface ProjektZeit {
  budget_min: number;
  budget_eigen: number;
  wochen: { von: string; woche: string; termine_min: number; aufgaben_min: number; summe_min: number }[];
  diese_woche: { geleistet_min: number; verplant_min: number; frei_min: number | null };
  schnitt_min: number;
  ohne_dauer: number;
  letzte_arbeit: string | null;
  termine_fehlen: boolean;
  aufgaben_fehlen: boolean;
}

/** Eine Karte der Startseite: oberstes Projekt mit Summen ueber alle Unterprojekte (GET /api/lage). */
export interface LageKarte {
  id: number;
  slug: string;
  name: string;
  status: string;
  unterprojekte: number;
  offen: number;
  hoch: number;
  ueberfaellig: number;
  erledigt_7: number;
  schritt: string | null;
  schritt_projekt: string | null;
  naechstes: Zeitpunkt | null;
  zuletzt_bewegt: string | null;
  budget: { budget_cent: number | null; ausgaben_cent: number; rest_cent: number | null } | null;
}

export interface Lage {
  heute: string;
  tage: number;
  karten: LageKarte[];
  zeitleiste: Zeitpunkt[];
  projekte: Record<string, { id: number; name: string }>;
  aufgaben_fehlen: boolean;
  termine_fehlen: boolean;
}
