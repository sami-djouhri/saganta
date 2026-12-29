/** Formularfelder zu dem Rumpf, den `kontakte-api` erwartet. */
import type { Jahrestag } from '#lib/typen.ts';
import {
  adressenAus,
  beziehungenAus,
  einzelfelder,
  emailsAus,
  linksAus,
  telefoneAus,
  type Beziehung,
  type Verweis,
} from '#lib/mehrfach.ts';

function feld(fd: FormData, name: string): string | null {
  const wert = String(fd.get(name) ?? '').trim();
  return wert || null;
}

/**
 * Jahrestage kommen als parallele Felder `jt_bezeichnung` / `jt_datum`.
 * Zeilen mit nur einer Haelfte fallen weg statt den ganzen Kontakt abzulehnen;
 * eine leere neue Zeile ist der Normalfall.
 */
export function jahrestageAus(fd: FormData): Jahrestag[] {
  const namen = fd.getAll('jt_bezeichnung').map((v) => String(v).trim());
  const daten = fd.getAll('jt_datum').map((v) => String(v).trim());
  const ergebnis: Jahrestag[] = [];
  namen.forEach((bezeichnung, i) => {
    const datum = daten[i] ?? '';
    if (bezeichnung && /^\d{4}-\d{2}-\d{2}$/.test(datum)) ergebnis.push({ bezeichnung, datum });
  });
  return ergebnis;
}

/** Parallele Felder `<vorsilbe>_art` / `<vorsilbe>_wert` zu Einträgen. */
function paare(fd: FormData, a: string, b: string): Record<string, string>[] {
  const links = fd.getAll(a).map((v) => String(v));
  return fd.getAll(b).map((v, i) => ({ [a]: links[i] ?? '', [b]: String(v) }));
}

function liste(fd: FormData, vorsilbe: string, einzel: string): { art: string; wert: string }[] {
  if (!fd.has(`${vorsilbe}_wert`)) {
    // Ein Formular ohne Listenzeilen (älterer Stand): das Einzelfeld ist der eine Eintrag.
    const w = feld(fd, einzel);
    return w ? [{ art: vorsilbe === 'adr' ? 'wohnung' : 'sonst', wert: w }] : [];
  }
  return paare(fd, `${vorsilbe}_art`, `${vorsilbe}_wert`).map((p) => ({ art: p[`${vorsilbe}_art`]!, wert: p[`${vorsilbe}_wert`]! }));
}

export function linksAusFormular(fd: FormData): Verweis[] {
  return linksAus(paare(fd, 'link_bez', 'link_url').map((p) => ({ bezeichnung: p.link_bez, url: p.link_url })));
}

export function beziehungenAusFormular(fd: FormData): Beziehung[] {
  const arten = fd.getAll('bez_art').map((v) => String(v));
  const ids = fd.getAll('bez_kontakt').map((v) => String(v));
  const namen = fd.getAll('bez_name').map((v) => String(v));
  return beziehungenAus(arten.map((art, i) => ({ art, kontakt_id: ids[i] || null, name: namen[i] ?? '' })));
}

export function kontaktAus(fd: FormData) {
  const telefone = telefoneAus(liste(fd, 'tel', 'telefon'));
  const emails = emailsAus(liste(fd, 'mail', 'email'));
  const adressen = adressenAus(liste(fd, 'adr', 'adresse'));
  return {
    name: feld(fd, 'name') ?? '',
    ...einzelfelder({ telefone, emails, adressen }),
    telefone,
    emails,
    adressen,
    links: linksAusFormular(fd),
    beziehungen: beziehungenAusFormular(fd),
    geburtstag: feld(fd, 'geburtstag'),
    gruppe: feld(fd, 'gruppe'),
    notiz: feld(fd, 'notiz'),
    jahrestage: jahrestageAus(fd),
  };
}
