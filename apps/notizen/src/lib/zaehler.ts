
export interface Zaehler {
  alle: number;
  /** null: der Aufgaben-Dienst hat nicht geantwortet. */
  offen: number | null;
  angeheftet: number;
  /** null: kein Tagesbeginn mitgegeben. */
  heute: number | null;
}

export const BERLIN = 'Europe/Berlin';

export function tagesbeginn(jetzt: Date = new Date(), zone: string = BERLIN): string {
  const teile = new Intl.DateTimeFormat('en-CA', {
    timeZone: zone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(jetzt);
  const t = Object.fromEntries(teile.map((p) => [p.type, p.value]));
  // Wandzeit in der Zone, dann der Versatz zwischen Wandzeit und UTC: so wird
  // aus "heute 00:00 Berlin" ein eindeutiger Zeitpunkt, auch an Umstelltagen.
  const wand = Date.UTC(Number(t.year), Number(t.month) - 1, Number(t.day), Number(t.hour), Number(t.minute), Number(t.second));
  const versatzMs = wand - Math.floor(jetzt.getTime() / 1000) * 1000;
  const beginnWand = Date.UTC(Number(t.year), Number(t.month) - 1, Number(t.day));
  return new Date(beginnWand - versatzMs).toISOString();
}

/** Die Frage an den Zähler aus der Frage an die Liste: ohne Deckel, Reihenfolge und die beiden Knöpfe. */
export function zaehlerFrage(frage: URLSearchParams, heuteAb: string): URLSearchParams {
  const z = new URLSearchParams(frage);
  for (const feld of ['limit', 'sortierung', 'nur_offen', 'geaendert_ab']) z.delete(feld);
  z.set('heute_ab', heuteAb);
  return z;
}

/** Rückfall, wenn der Zähler nicht antwortet oder ein Projektfilter aktiv ist: die geladenen Notizen. */
export function zaehlerAusListe(
  notizen: { angeheftet: boolean; geaendert_am: string; aufgaben_offen?: number | null }[],
  istHeute: (n: { geaendert_am: string }) => boolean,
): Zaehler {
  return {
    alle: notizen.length,
    offen: notizen.filter((n) => (n.aufgaben_offen ?? 0) > 0).length,
    angeheftet: notizen.filter((n) => n.angeheftet).length,
    heute: notizen.filter(istHeute).length,
  };
}
