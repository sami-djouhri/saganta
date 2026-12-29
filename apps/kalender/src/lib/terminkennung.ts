import type { KalenderEvent } from '#lib/kalender-bff.ts';

export function einzelKennung<T extends KalenderEvent>(ev: T): T & { vorkommen_id?: string } {
  const id = String(ev.id ?? '');
  if (!id.includes('::') || ev.recurrence_rule) return ev;
  return { ...ev, id: ev.series_id || id.split('::')[0], vorkommen_id: id };
}

/** Die Kennung, an der Notizen eines Termins haengen (wie `server/notizen.terminKennung`). */
export function notizKennung(ev: { id: string; vorkommen_id?: string }): string {
  return ev.vorkommen_id ?? ev.id;
}
