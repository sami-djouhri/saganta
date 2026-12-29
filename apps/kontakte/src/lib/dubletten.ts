import type { Jahrestag, TerminVerweis } from '#lib/typen.ts';
import { einzelfelder, listenVon, type Beziehung, type Eintrag, type Verweis } from '#lib/mehrfach.ts';

/** Was beide Regeln von einem Kontakt brauchen; passt auf `KontaktSicht`. */
export interface DublettenKontakt {
  id: string;
  name: string;
  telefon: string | null;
  email: string | null;
  adresse: string | null;
  geburtstag: string | null;
  gruppe: string | null;
  notiz: string | null;
  jahrestage: Jahrestag[];
  termine: TerminVerweis[];
  gesperrt?: boolean;
  telefone?: Eintrag[];
  emails?: Eintrag[];
  adressen?: Eintrag[];
  links?: Verweis[];
  beziehungen?: Beziehung[];
  zusatz?: string | null;
}

export interface Paar<K extends DublettenKontakt = DublettenKontakt> {
  a: K;
  b: K;
  grund: 'gleiche Nummer' | 'gleiche Mail' | 'gleicher Name: dieselbe Person?';
  /** `false`: nur gleicher Name, eine Frage statt eines Befunds. */
  sicher: boolean;
  /** Gleicher Name aus einem Wort: ein Zusatz würde die beiden unterscheiden. */
  zusatzHilft: boolean;
}

/** Reihenfolgefreie Kennung eines Paars (wie `Dubletten.schluessel` in der App). */
export function paarSchluessel(x: string, y: string): string {
  return x <= y ? `${x}|${y}` : `${y}|${x}`;
}

const VERSCHIEDEN_ABLAGE = 'saganta-kontakte-verschieden';

/** Als verschiedene Personen markierte Paare, nur im Browser. */
export function verschiedenLaden(ablage: Pick<Storage, 'getItem'> | null): Set<string> {
  try {
    const roh = JSON.parse(ablage?.getItem(VERSCHIEDEN_ABLAGE) ?? '[]');
    return new Set(Array.isArray(roh) ? roh.filter((s): s is string => typeof s === 'string') : []);
  } catch {
    return new Set();
  }
}

export function verschiedenMerken(ablage: Pick<Storage, 'getItem' | 'setItem'> | null, schluessel: string): Set<string> {
  const neu = verschiedenLaden(ablage);
  neu.add(schluessel);
  ablage?.setItem(VERSCHIEDEN_ABLAGE, JSON.stringify([...neu]));
  return neu;
}

/** Das Ergebnis des Zusammenführens, Felder wie im Formular. */
export interface Entwurf {
  name: string;
  telefon: string | null;
  email: string | null;
  adresse: string | null;
  geburtstag: string | null;
  gruppe: string | null;
  notiz: string | null;
  jahrestage: Jahrestag[];
  telefone?: Eintrag[];
  emails?: Eintrag[];
  adressen?: Eintrag[];
  links?: Verweis[];
  beziehungen?: Beziehung[];
  zusatz?: string | null;
}

/** `+49 151 123`, `0049151123` und `0151 123` werden gleich: `49151123` (wie `Rufnummer.vergleichbar`). */
export function rufnummerVergleichbar(nummer: string, land = '49'): string {
  const roh = nummer.trim();
  const ziffern = roh.replace(/\D/g, '');
  if (!ziffern) return '';
  if (roh.startsWith('+')) return ziffern;
  if (ziffern.startsWith('00')) return ziffern.slice(2);
  if (ziffern.startsWith('0')) return land + ziffern.slice(1);
  return land + ziffern;
}

function name(n: string): string {
  return n.trim().toLowerCase().split(/\s+/).filter(Boolean).sort().join(' ');
}

/** Alle vergleichbaren Nummern eines Kontakts (ab sechs Ziffern). */
function nummern(k: DublettenKontakt): Set<string> {
  return new Set(listenVon(k).telefone.map((t) => rufnummerVergleichbar(t.wert)).filter((v) => v.length >= 6));
}

function mails(k: DublettenKontakt): Set<string> {
  return new Set(listenVon(k).emails.map((m) => m.wert.trim().toLowerCase()).filter(Boolean));
}

const teilen = (x: Set<string>, y: Set<string>) => [...x].some((v) => y.has(v));

export function finden<K extends DublettenKontakt>(kontakte: K[], verschieden: Set<string> = new Set()): Paar<K>[] {
  const offen = kontakte.filter((k) => !k.gesperrt);
  const paare: Paar<K>[] = [];
  const gesehen = new Set<string>();
  for (let i = 0; i < offen.length; i++) {
    for (let j = i + 1; j < offen.length; j++) {
      const a = offen[i]!;
      const b = offen[j]!;
      const schluessel = paarSchluessel(a.id, b.id);
      if (verschieden.has(schluessel) || gesehen.has(schluessel)) continue;
      const za = a.zusatz?.trim().toLowerCase() ?? '';
      const zb = b.zusatz?.trim().toLowerCase() ?? '';
      const unterschieden = Boolean(za && zb && za !== zb);
      const grund: Paar['grund'] | null =
        teilen(nummern(a), nummern(b)) ? 'gleiche Nummer'
        : teilen(mails(a), mails(b)) ? 'gleiche Mail'
        : !unterschieden && name(a.name) && name(a.name) === name(b.name) ? 'gleicher Name: dieselbe Person?'
        : null;
      if (!grund) continue;
      gesehen.add(schluessel);
      const sicher = grund !== 'gleicher Name: dieselbe Person?';
      paare.push({ a, b, grund, sicher, zusatzHilft: !sicher && a.name.trim().split(/\s+/).length === 1 });
    }
  }
  // Sichere Paare zuerst, die Fragen danach (stabil, wie in der App).
  return [...paare.filter((p) => p.sicher), ...paare.filter((p) => !p.sicher)];
}

function wahl(x: string | null | undefined, y: string | null | undefined): string | null {
  if (x && x.trim()) return x;
  return y ?? null;
}

/**
 * `behalten` gewinnt bei jedem Feld, das er hat; leere Felder kommen von `dazu`.
 * Jahrestage und Termine werden vereinigt, zwei verschiedene Notizen untereinander gestellt.
 */
export function zusammen(behalten: DublettenKontakt, dazu: DublettenKontakt): { entwurf: Entwurf; termine: TerminVerweis[] } {
  const notizen = [behalten.notiz, dazu.notiz].filter((n): n is string => !!n && !!n.trim());
  const notiz = [...new Set(notizen)].join('\n\n');
  const tageGesehen = new Set<string>();
  const jahrestage: Jahrestag[] = [];
  for (const j of [...(behalten.jahrestage ?? []), ...(dazu.jahrestage ?? [])]) {
    const s = j.bezeichnung.trim().toLowerCase() + '\n' + j.datum;
    if (tageGesehen.has(s)) continue;
    tageGesehen.add(s);
    jahrestage.push({ bezeichnung: j.bezeichnung, datum: j.datum });
  }
  const refs = new Set<string>();
  const termine: TerminVerweis[] = [];
  for (const t of [...(behalten.termine ?? []), ...(dazu.termine ?? [])]) {
    if (refs.has(t.ref)) continue;
    refs.add(t.ref);
    termine.push(t);
  }
  const lb = listenVon(behalten);
  const ld = listenVon(dazu);
  // Listen vereinigt, die des behaltenen zuerst (sein erster Eintrag bleibt der erste).
  const vereinigt = <T>(x: T[], y: T[], schluessel: (e: T) => string) => {
    const da = new Set<string>();
    return [...x, ...y].filter((e) => {
      const s = schluessel(e);
      if (!s || da.has(s)) return false;
      da.add(s);
      return true;
    });
  };
  const telefone = vereinigt(lb.telefone, ld.telefone, (t) => rufnummerVergleichbar(t.wert) || t.wert).slice(0, 10);
  const emails = vereinigt(lb.emails, ld.emails, (m) => m.wert.trim().toLowerCase()).slice(0, 10);
  const adressen = vereinigt(lb.adressen, ld.adressen, (a) => a.wert.trim().toLowerCase()).slice(0, 5);
  const links = vereinigt(lb.links, ld.links, (l) => l.url).slice(0, 10);
  const beziehungen = vereinigt(
    // Eine Beziehung zwischen den beiden zusammengeführten fällt weg.
    [...lb.beziehungen, ...ld.beziehungen].filter((b) => b.kontakt_id !== behalten.id && b.kontakt_id !== dazu.id),
    [],
    (b) => `${b.art.toLowerCase()}\n${b.kontakt_id ?? b.name.toLowerCase()}`,
  ).slice(0, 30);
  return {
    entwurf: {
      name: wahl(behalten.name, dazu.name) ?? '',
      ...einzelfelder({ telefone, emails, adressen }),
      telefone,
      emails,
      adressen,
      links,
      beziehungen,
      geburtstag: wahl(behalten.geburtstag, dazu.geburtstag),
      gruppe: wahl(behalten.gruppe, dazu.gruppe),
      notiz: notiz || null,
      jahrestage,
      zusatz: wahl(behalten.zusatz, dazu.zusatz)?.trim() || null,
    },
    termine,
  };
}

/** Ein Entwurf als Formular, damit er denselben Speicherweg nimmt wie eine Eingabe. */
export function alsFormular(e: Entwurf): FormData {
  const fd = new FormData();
  fd.set('name', e.name);
  for (const feld of ['telefon', 'email', 'adresse', 'geburtstag', 'gruppe', 'notiz'] as const) fd.set(feld, e[feld] ?? '');
  // Die Listen als Formularzeilen; ohne sie gilt das Einzelfeld (Entwurf aus älterer Quelle).
  const l = listenVon(e);
  for (const [vorsilbe, liste] of [['tel', l.telefone], ['mail', l.emails], ['adr', l.adressen]] as const) {
    for (const x of liste) {
      fd.append(`${vorsilbe}_art`, x.art);
      fd.append(`${vorsilbe}_wert`, x.wert);
    }
  }
  for (const v of l.links) {
    fd.append('link_bez', v.bezeichnung);
    fd.append('link_url', v.url);
  }
  for (const b of l.beziehungen) {
    fd.append('bez_art', b.art);
    fd.append('bez_kontakt', b.kontakt_id ?? '');
    fd.append('bez_name', b.name);
  }
  for (const j of e.jahrestage) {
    fd.append('jt_bezeichnung', j.bezeichnung);
    fd.append('jt_datum', j.datum);
  }
  // Nur wenn der Entwurf ihn kennt (Zusammenführen); fehlt das Feld, bleibt der bisherige Zusatz.
  if (e.zusatz !== undefined) fd.set('zusatz', e.zusatz ?? '');
  return fd;
}
