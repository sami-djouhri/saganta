
const WOCHENTAGE = ['Sonntag', 'Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag'];
const MONATE = [
  'Januar', 'Februar', 'März', 'April', 'Mai', 'Juni',
  'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember',
];

function zerlegen(datum: string): [number, number, number] {
  const teile = datum.split('-').map(Number);
  return [teile[0] || 1970, teile[1] || 1, teile[2] || 1];
}

export function verschieben(datum: string, tage: number): string {
  const [j, m, t] = zerlegen(datum);
  // Date.UTC rechnet ohne Zeitzone, also ohne Sommerzeitsprung.
  const ms = Date.UTC(j, m - 1, t) + tage * 86_400_000;
  return new Date(ms).toISOString().slice(0, 10);
}

export function wochentag(datum: string): string {
  const [j, m, t] = zerlegen(datum);
  return WOCHENTAGE[new Date(Date.UTC(j, m - 1, t)).getUTCDay()] ?? '';
}

export function langformat(datum: string): string {
  const [j, m, t] = zerlegen(datum);
  return `${wochentag(datum)}, ${t}. ${MONATE[m - 1] ?? ''} ${j}`;
}

export function kurzformat(datum: string): string {
  const [, m, t] = zerlegen(datum);
  return `${t}.${m}.`;
}

/** Wie viele Tage hat dieser Monat? Schaltjahre inbegriffen. */
export function tageImMonat(jahr: number, monat: number): number {
  return new Date(Date.UTC(jahr, monat, 0)).getUTCDate();
}

/** Wochentag des Monatsersten, Montag als 0. Traegt das Monatsraster. */
export function ersterWochentag(jahr: number, monat: number): number {
  return (new Date(Date.UTC(jahr, monat - 1, 1)).getUTCDay() + 6) % 7;
}

export const MONATSNAMEN = MONATE;
