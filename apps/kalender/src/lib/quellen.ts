export interface GeseheneQuelle {
  dienst: string;
  kennung: string;
  minuten: number;
  zuletzt: string;
  habit_id: string | null;
  habit_name: string | null;
  quelle_id: string | null;
  /** `app` = Telefon (App-Regeln der Kalender-App), `kalender` = Timer, leer = hier pflegbar. */
  verwaltet: string;
}

export function quelleText(q: Pick<GeseheneQuelle, 'dienst' | 'kennung'>): string {
  return q.kennung ? `${q.dienst} · ${q.kennung}` : q.dienst;
}

/** Was an dieser Gewohnheit hängt, die mit den meisten Minuten zuerst. */
export function quellenFuer(quellen: GeseheneQuelle[], habitId: string): GeseheneQuelle[] {
  return quellen.filter((q) => q.habit_id === habitId).sort((a, b) => b.minuten - a.minuten);
}

/** Was noch an keinem Ziel hängt und hier gepflegt werden darf. */
export function freieQuellen(quellen: GeseheneQuelle[]): GeseheneQuelle[] {
  return quellen.filter((q) => !q.habit_id && !q.verwaltet);
}

/** Wert einer Auswahl-Option; die Kennung darf jedes Zeichen enthalten. */
export function wahlWert(q: Pick<GeseheneQuelle, 'dienst' | 'kennung'>): string {
  return `${encodeURIComponent(q.dienst)}/${encodeURIComponent(q.kennung)}`;
}

export function wahlLesen(wert: string): { dienst: string; kennung: string } | null {
  const [roherDienst, roheKennung, ...rest] = wert.split('/');
  if (roherDienst === undefined || roheKennung === undefined || rest.length > 0) return null;
  try {
    const dienst = decodeURIComponent(roherDienst).trim();
    const kennung = decodeURIComponent(roheKennung);
    if (!dienst || dienst.length > 30 || kennung.length > 100) return null;
    return { dienst, kennung };
  } catch {
    return null;
  }
}

export function minutenText(minuten: number): string {
  if (minuten < 60) return `${minuten} min`;
  const h = Math.round((minuten / 60) * 10) / 10;
  return `${String(h).replace('.', ',')} h`;
}
