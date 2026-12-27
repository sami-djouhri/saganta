
export interface ChatZeile {
  rolle: 'nutzer' | 'assistent';
  text: string;
}

export interface KartenOption {
  text: string;
  daten: Record<string, unknown>;
}

export interface Vorschlagskarte {
  id: string;
  art: string;
  text: string;
  optionen: KartenOption[];
  hinweis?: string | null;
}

export interface AssistentAntwort {
  antwort: string;
  karten: Vorschlagskarte[];
  verworfen: { art?: string | null; grund: string }[];
  modell?: string | null;
}

/** Ein Aufruf am kalender-bff; mehrere laufen nacheinander. */
export interface Aufruf {
  methode: 'POST' | 'PUT' | 'DELETE';
  pfad: string;
  rumpf?: Record<string, unknown>;
}

export type Umfang = 'dieser' | 'ab_hier' | 'alle';

/** Grenzen wie `AssistentIn` im kalender-bff. */
export const NACHRICHT_MAX = 1000;
export const VERLAUF_MAX = 20;
const ZEILE_MAX = 2000;

const DATUM = /^\d{4}-\d{2}-\d{2}$/;
const ZEITPUNKT = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$/;
/**
 * Kartenarten ueber den Grundbestand hinaus, die diese Fassung ausfuehrt. Der
 * BFF schickt sie nur, wenn sie hier stehen; sonst bekaeme eine aeltere
 * Fassung eine Karte, die beim Klick nichts tut.
 */
export const KANN = ['aufgabe_einplanen'] as const;
/** Felder eines Termins, die eine Karte tragen darf (`EventUpsertRequest` der App). */
const TERMIN_FELDER = ['calendar_id', 'title', 'description', 'location', 'start', 'end', 'all_day', 'recurrence_rule'] as const;

export function umfangAus(text: unknown): Umfang | null {
  return text === 'dieser' || text === 'ab_hier' || text === 'alle' ? text : null;
}

/** Serie und Datum aus einer Instanz-Kennung (`basis::JJJJ-MM-TT`), sonst null. */
export function vorkommenAus(id: string | null | undefined): { serie: string; datum: string } | null {
  if (!id) return null;
  const teile = id.split('::');
  if (teile.length < 2 || !teile[0]) return null;
  const datum = teile.slice(1).join('::').slice(0, 10);
  return DATUM.test(datum) ? { serie: teile[0], datum } : null;
}

function text(x: unknown): string | null {
  return typeof x === 'string' && x.trim() !== '' ? x : null;
}

function objekt(x: unknown): Record<string, unknown> | null {
  return typeof x === 'object' && x !== null && !Array.isArray(x) ? (x as Record<string, unknown>) : null;
}

/** Nur die bekannten Felder; ohne Titel, Beginn oder Ende kein Termin. */
function terminAus(x: unknown): Record<string, unknown> | null {
  const o = objekt(x);
  if (!o || !text(o.title) || !text(o.start) || !text(o.end)) return null;
  const t: Record<string, unknown> = {};
  for (const f of TERMIN_FELDER) if (o[f] !== undefined) t[f] = o[f];
  return t;
}

const seg = encodeURIComponent;

/**
 * Die Aufrufe zu einer Karte, oder `null`, wenn die Daten nicht zur Art
 * passen: die Karte wird dann nicht ausgefuehrt, statt etwas zu raten.
 *
 * @param kalenderVorgabe Kalender fuer neue Termine, falls die Karte keinen nennt.
 * @param schluessel Anlegeschluessel fuer neue Termine (doppelter Klick legt nicht doppelt an).
 */
export function kartenAufrufe(
  art: string,
  datenRoh: unknown,
  kalenderVorgabe: string | null,
  schluessel: () => string,
): Aufruf[] | null {
  const daten = objekt(datenRoh);
  if (!daten) return null;
  const anlegen = (t: Record<string, unknown>): Aufruf => ({
    methode: 'POST',
    pfad: '/api/events',
    rumpf: { ...t, anlege_schluessel: schluessel() },
  });

  switch (art) {
    case 'termin_anlegen': {
      const t = terminAus(daten.termin);
      if (!t) return null;
      const kalender = text(t.calendar_id) ?? kalenderVorgabe;
      if (!kalender) return null;
      return [anlegen({ ...t, calendar_id: kalender })];
    }
    case 'termin_aendern': {
      const t = terminAus(daten.termin);
      const id = text(daten.termin_id);
      if (!t || !id) return null;
      const umfang = umfangAus(daten.umfang);
      const v = vorkommenAus(id);
      if (v && umfang === 'dieser') {
        return [
          { methode: 'DELETE', pfad: `/api/events/${seg(v.serie)}/instances/${v.datum}` },
          anlegen({ ...t, recurrence_rule: null }),
        ];
      }
      if (v && umfang === 'ab_hier') {
        const regel = text(t.recurrence_rule);
        return [
          { methode: 'POST', pfad: `/api/events/${seg(v.serie)}/truncate?occ_date=${v.datum}` },
          anlegen({ ...t, recurrence_rule: regel }),
        ];
      }
      // Einzeltermin oder „alle": aendern am Ort, die Regel laesst der BFF stehen.
      return [{ methode: 'PUT', pfad: `/api/events/${seg(id)}`, rumpf: t }];
    }
    case 'termin_loeschen': {
      const id = text(daten.termin_id);
      if (!id) return null;
      const umfang = umfangAus(daten.umfang);
      const v = vorkommenAus(id);
      if (v && umfang === 'dieser') return [{ methode: 'DELETE', pfad: `/api/events/${seg(v.serie)}/instances/${v.datum}` }];
      if (v && umfang === 'ab_hier') return [{ methode: 'POST', pfad: `/api/events/${seg(v.serie)}/truncate?occ_date=${v.datum}` }];
      if (v && umfang === 'alle') return [{ methode: 'DELETE', pfad: `/api/events/${seg(v.serie)}` }];
      return [{ methode: 'DELETE', pfad: `/api/events/${seg(id)}` }];
    }
    case 'aufgabe_anlegen': {
      const a = objekt(daten.aufgabe);
      if (!a || !text(a.title)) return null;
      return [{ methode: 'POST', pfad: '/api/todos', rumpf: a }];
    }
    case 'aufgabe_erledigt': {
      const id = text(daten.aufgabe_id);
      return id ? [{ methode: 'POST', pfad: `/api/todos/${seg(id)}/complete` }] : null;
    }
    case 'aufgabe_einplanen': {
      // Die Aufgabe selbst bekommt Tag und Uhrzeit (Aufgaben-Dienst), kein Termin daneben.
      const id = text(daten.aufgabe_id);
      const start = text(daten.start);
      const ende = text(daten.ende);
      if (!id || !start || !ende || !ZEITPUNKT.test(start) || !ZEITPUNKT.test(ende) || ende <= start) return null;
      return [{ methode: 'POST', pfad: `/api/aufgaben/${seg(id)}/einplanen`, rumpf: { start, ende } }];
    }
    case 'sitzung_verschieben': {
      const id = text(daten.sitzung_id);
      return id ? [{ methode: 'POST', pfad: `/api/habits/sessions/${seg(id)}/action`, rumpf: { action: 'dismissed' } }] : null;
    }
    case 'tagestyp_setzen':
    case 'urlaub_bereich': {
      const von = text(daten.von);
      const bis = text(daten.bis);
      const typ = text(daten.typ);
      if (!von || !bis || !typ || !DATUM.test(von) || !DATUM.test(bis) || bis < von) return null;
      // Ein einzelner Tag gilt auch am Wochenende („Samstag krank"), ein
      // Zeitraum wie im Urlaubsdialog nur an Werktagen (wie die App).
      return [{
        methode: 'POST',
        pfad: '/api/day-type/set-range',
        rumpf: { von, bis, day_type: typ, half: false, nur_wochentage: von !== bis },
      }];
    }
    case 'ziel_anlegen': {
      const z = objekt(daten.ziel);
      if (!z || !text(z.title) || !text(z.date)) return null;
      return [{ methode: 'POST', pfad: '/api/goals', rumpf: z }];
    }
    case 'pause_aktion': {
      const minuten = typeof daten.minuten === 'number' ? daten.minuten : null;
      const sitzung = text(daten.sitzung_id);
      const rumpf = (r: Record<string, unknown>): Aufruf[] => [{ methode: 'POST', pfad: '/api/chat/aktion', rumpf: r }];
      switch (daten.aktion) {
        case 'schieben':
          return sitzung && minuten !== null ? rumpf({ aktion: 'schieben', session_id: sitzung, minuten }) : null;
        case 'verlaengern':
          return rumpf({ aktion: 'verlaengern', minuten: minuten ?? 5 });
        case 'timer_anhalten':
          return rumpf({ aktion: 'timer_anhalten' });
        default:
          return null;
      }
    }
    default:
      return null;
  }
}

/** Kalender fuer neue Termine wie in der App: „Termine", sonst der erste. */
export function kalenderVorgabe(kalender: { id: string; name?: string }[]): string | null {
  return (kalender.find((k) => k.name === 'Termine') ?? kalender[0])?.id ?? null;
}

/** Prueft die Frage aus dem Browser; der Verlauf wird auf die letzten Zeilen gekappt. */
export function pruefeFrage(roh: unknown): { nachricht: string; verlauf: ChatZeile[] } | { fehler: string } {
  const o = objekt(roh);
  const nachricht = typeof o?.nachricht === 'string' ? o.nachricht.trim() : '';
  if (!nachricht) return { fehler: 'Nachricht fehlt.' };
  if (nachricht.length > NACHRICHT_MAX) return { fehler: `Höchstens ${NACHRICHT_MAX} Zeichen.` };
  const verlauf = (Array.isArray(o?.verlauf) ? o.verlauf : [])
    .filter((z): z is ChatZeile => {
      const zo = objekt(z);
      return !!zo && (zo.rolle === 'nutzer' || zo.rolle === 'assistent') && typeof zo.text === 'string';
    })
    .map((z) => ({ rolle: z.rolle, text: z.text.slice(0, ZEILE_MAX) }))
    .slice(-VERLAUF_MAX);
  return { nachricht, verlauf };
}

/** Nimmt nur eine lesbare Antwort des Dienstes. */
export function alsAntwort(roh: unknown): AssistentAntwort | null {
  const o = objekt(roh);
  if (!o || typeof o.antwort !== 'string') return null;
  const karten = (Array.isArray(o.karten) ? o.karten : [])
    .map(objekt)
    .filter((k): k is Record<string, unknown> => !!k && typeof k.art === 'string' && Array.isArray(k.optionen))
    .map((k, i) => ({
      id: typeof k.id === 'string' ? k.id : `k${i + 1}`,
      art: k.art as string,
      text: typeof k.text === 'string' ? k.text : '',
      hinweis: typeof k.hinweis === 'string' ? k.hinweis : null,
      optionen: (k.optionen as unknown[])
        .map(objekt)
        .filter((op): op is Record<string, unknown> => !!op && !!objekt(op.daten))
        .map((op) => ({ text: typeof op.text === 'string' ? op.text : 'Übernehmen', daten: op.daten as Record<string, unknown> })),
    }));
  const verworfen = (Array.isArray(o.verworfen) ? o.verworfen : [])
    .map(objekt)
    .filter((v): v is Record<string, unknown> => !!v && typeof v.grund === 'string')
    .map((v) => ({ art: typeof v.art === 'string' ? v.art : null, grund: v.grund as string }));
  return { antwort: o.antwort, karten, verworfen, modell: typeof o.modell === 'string' ? o.modell : null };
}
