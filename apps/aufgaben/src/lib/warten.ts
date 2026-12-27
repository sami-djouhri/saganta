import type { Aufgabe } from './aufgaben-bff';
import { istOffen, pool, tagePlus } from './ordnen';

export function wartend(alle: Aufgabe[], heute: string): Set<string> {
  const offen = alle.filter(istOffen);
  const offeneIds = new Set(offen.map((a) => a.id));
  return new Set(
    offen
      .filter((a) => {
        const bis = a.wartet_bis?.slice(0, 10);
        if (bis) return bis > heute;
        if (a.wartet_auf_id) return offeneIds.has(a.wartet_auf_id);
        return !!a.wartet_grund?.trim();
      })
      .map((a) => a.id),
  );
}

/** Der Vorrat ohne Wartendes: das verteilt der Planer nicht, also zaehlt es dort nicht. */
export function vorratOhneWartendes(alle: Aufgabe[], heute: string): Aufgabe[] {
  const warten = wartend(alle, heute);
  return pool(alle, heute).filter((a) => !warten.has(a.id));
}

/** Wartendes nach der naechsten Wiedervorlage; ohne Datum ans Ende, dort nach Titel. */
export function nachWiedervorlage(liste: Aufgabe[]): Aufgabe[] {
  return [...liste].sort((a, b) => {
    const da = a.wartet_bis ?? null;
    const db = b.wartet_bis ?? null;
    if ((da === null) !== (db === null)) return da === null ? 1 : -1;
    if (da !== null && db !== null && da !== db) return da < db ? -1 : 1;
    return a.title.toLowerCase().localeCompare(b.title.toLowerCase());
  });
}

function kuerzen(text: string, laenge: number): string {
  return text.length <= laenge ? text : text.slice(0, laenge - 1).trimEnd() + '…';
}

function kurzDatum(iso: string): string {
  const t = iso.slice(0, 10).split('-');
  if (t.length !== 3) return iso;
  const tag = Number(t[2]);
  const monat = Number(t[1]);
  return Number.isInteger(tag) && Number.isInteger(monat) && tag > 0 && monat > 0 ? `${tag}.${monat}.` : iso;
}

export function warteEtikett(a: Aufgabe, titelVon: (id: string) => string | undefined): string {
  if (a.wartet_bis) return `wartet bis ${kurzDatum(a.wartet_bis)}`;
  if (a.wartet_auf_id) return `wartet auf „${kuerzen(titelVon(a.wartet_auf_id) ?? 'andere Aufgabe', 28)}“`;
  const grund = a.wartet_grund?.trim();
  return grund ? `wartet: ${kuerzen(grund, 32)}` : 'wartet';
}

export function monatePlus(datum: string, monate: number): string {
  const [j, m, t] = datum.split('-').map(Number);
  const ziel = (j || 1970) * 12 + ((m || 1) - 1) + monate;
  const jahr = Math.floor(ziel / 12);
  const monat = ziel % 12;
  const letzter = new Date(Date.UTC(jahr, monat + 1, 0)).getUTCDate();
  return `${String(jahr).padStart(4, '0')}-${String(monat + 1).padStart(2, '0')}-${String(Math.min(t || 1, letzter)).padStart(2, '0')}`;
}

/** Die Wahl der Wiedervorlage: Text und Tag, `null` heisst nicht mehr warten. */
export function wiedervorlagen(heute: string): { text: string; tag: string | null }[] {
  return [
    { text: 'In einer Woche', tag: tagePlus(heute, 7) },
    { text: 'In zwei Wochen', tag: tagePlus(heute, 14) },
    { text: 'In einem Monat', tag: monatePlus(heute, 1) },
    { text: 'In drei Monaten', tag: monatePlus(heute, 3) },
    { text: 'Nicht mehr warten', tag: null },
  ];
}

/**
 * Was „Wiedervorlage“ an den Dienst schickt: ein Tag setzt `wartet_bis`, leer
 * heisst nicht mehr warten. Dann gehen Datum, Bezug und Grund weg, sonst wartete
 * eine Aufgabe mit Grund nach dem Leeren des Datums weiter (wie die App).
 */
export function wiedervorlageFelder(bis: string): Record<string, string | null> | { fehler: string } {
  const tag = bis.trim();
  if (!tag) return { wartet_bis: null, wartet_auf_id: null, wartet_grund: null };
  if (!/^\d{4}-\d{2}-\d{2}$/.test(tag)) return { fehler: 'Datum unlesbar.' };
  return { wartet_bis: tag };
}
