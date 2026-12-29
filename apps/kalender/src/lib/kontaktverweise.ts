import type { KalenderEvent } from '#lib/kalender-bff.ts';

/** Ein Kontakt an einem Termin, wie ihn die kontakte-api nennt. */
export interface KontaktVerweis {
  id: string;
  /** Verschlüsselter Kontakt: kein Name, nur der Weg in die Kontakte-App. */
  privat: boolean;
  name: string;
}

/** Antwort von `GET /api/verweise/termine`: nur Termine, an denen jemand hängt. */
export type VerweiseNachRef = Record<string, KontaktVerweis[]>;

export function kontakteAmTermin(
  ev: Pick<KalenderEvent, 'id' | 'recurrence_rule' | 'series_id'> & { vorkommen_id?: string },
  verweise: VerweiseNachRef,
): KontaktVerweis[] {
  const id = String(ev.id ?? '');
  if (!id) return [];
  const serie = Boolean(ev.recurrence_rule);
  const treffer: KontaktVerweis[] = [];
  const gesehen = new Set<string>();
  const nimm = (liste: KontaktVerweis[] | undefined) => {
    for (const k of liste ?? []) {
      if (!gesehen.has(k.id)) {
        gesehen.add(k.id);
        treffer.push(k);
      }
    }
  };
  if (serie) {
    nimm(verweise[ev.vorkommen_id ?? id]);
    if (ev.series_id) nimm(verweise[ev.series_id]);
  } else {
    const basis = id.split('::')[0];
    for (const [ref, liste] of Object.entries(verweise)) {
      if (ref === basis || ref.split('::')[0] === basis) nimm(liste);
    }
  }
  return treffer;
}

/** Kurztext für die Terminkarte: Namen der offenen Kontakte, private nur gezählt. */
export function kontakteKurz(liste: KontaktVerweis[]): string {
  const namen = liste.filter((k) => !k.privat && k.name).map((k) => k.name);
  const privat = liste.length - namen.length;
  const teile = [...namen];
  if (privat > 0) teile.push(privat === 1 ? '1 privater Kontakt' : `${privat} private Kontakte`);
  return teile.join(', ');
}
