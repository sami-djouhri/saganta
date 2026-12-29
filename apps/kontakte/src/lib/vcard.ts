import type { DublettenKontakt, Entwurf } from './dubletten';
import type { Jahrestag } from '#lib/typen.ts';
import { adressenAus, einzelfelder, emailsAus, listenVon, sichereUrl, telefoneAus } from '#lib/mehrfach.ts';

const TEL_TYP: Record<string, string> = { mobil: 'CELL', privat: 'HOME', arbeit: 'WORK', sonst: 'VOICE' };
const MAIL_TYP: Record<string, string> = { privat: 'HOME', arbeit: 'WORK', sonst: 'INTERNET' };
const ADR_TYP: Record<string, string> = { wohnung: 'HOME', arbeit: 'WORK', sonst: 'POSTAL' };

/** Art aus den `TYPE`-Parametern einer Zeile (`TEL;TYPE=WORK,VOICE` oder `TEL;WORK`). */
function artAus(kopf: string, feld: 'TEL' | 'EMAIL' | 'ADR'): string {
  const typen = kopf.toUpperCase().split(';').slice(1).flatMap((p) => p.replace(/^TYPE=/, '').split(','));
  if (typen.includes('CELL')) return 'mobil';
  if (typen.includes('WORK')) return 'arbeit';
  if (typen.includes('HOME')) return feld === 'ADR' ? 'wohnung' : 'privat';
  return feld === 'ADR' ? 'wohnung' : 'sonst';
}

function escape(s: string): string {
  return s.replace(/\\/g, '\\\\').replace(/\n/g, '\\n').replace(/,/g, '\\,').replace(/;/g, '\\;');
}

function unescape(s: string): string {
  let aus = '';
  for (let i = 0; i < s.length; i++) {
    const c = s[i]!;
    if (c === '\\' && i + 1 < s.length) {
      const n = s[i + 1]!;
      aus += n === 'n' || n === 'N' ? '\n' : n;
      i++;
    } else aus += c;
  }
  return aus;
}

const kodierer = new TextEncoder();
const bytes = (s: string) => kodierer.encode(s).length;

/** Zeilen über 75 Bytes falten (RFC 6350 3.2), ohne ein UTF-8-Zeichen zu zerschneiden. */
function falten(zeile: string): string {
  const teile: string[] = [];
  let rest = [...zeile];
  let grenze = 75;
  while (bytes(rest.join('')) > grenze) {
    let n = rest.length;
    while (bytes(rest.slice(0, n).join('')) > grenze) n--;
    teile.push(rest.slice(0, n).join(''));
    rest = rest.slice(n);
    grenze = 74;
  }
  teile.push(rest.join(''));
  return teile.join('\r\n ');
}

const basisDatum = (iso: string | null | undefined) => (iso && /^\d{4}-\d{2}-\d{2}$/.test(iso) ? iso : null);

export function schreiben(kontakte: DublettenKontakt[]): string {
  let aus = '';
  for (const k of kontakte.filter((k) => !k.gesperrt)) {
    const zeilen = ['BEGIN:VCARD', 'VERSION:3.0'];
    const teile = k.name.trim().split(/\s+/);
    const nach = teile.length > 1 ? teile[teile.length - 1]! : '';
    const vor = teile.length > 1 ? teile.slice(0, -1).join(' ') : (teile[0] ?? '');
    zeilen.push(`N:${escape(nach)};${escape(vor)};;;`);
    zeilen.push(`FN:${escape(k.name.trim())}`);
    const l = listenVon(k);
    for (const t of l.telefone) zeilen.push(`TEL;TYPE=${TEL_TYP[t.art] ?? 'VOICE'}:${escape(t.wert)}`);
    for (const m of l.emails) zeilen.push(`EMAIL;TYPE=${MAIL_TYP[m.art] ?? 'INTERNET'}:${escape(m.wert)}`);
    for (const a of l.adressen) zeilen.push(`ADR;TYPE=${ADR_TYP[a.art] ?? 'POSTAL'}:;;${escape(a.wert)};;;;`);
    for (const v of l.links) zeilen.push(`URL:${v.url}`);
    for (const b of l.beziehungen) zeilen.push(`X-SAGANTA-BEZIEHUNG:${escape(b.art)};${escape(b.name)}`);
    const g = basisDatum(k.geburtstag);
    if (g) zeilen.push(`BDAY:${g}`);
    const tage = (k.jahrestage ?? []).filter((j) => basisDatum(j.datum));
    // Zuerst die eigenen Zeilen: beim Wiedereinlesen trägt der Tag so seine Bezeichnung.
    for (const j of tage) zeilen.push(`X-SAGANTA-JAHRESTAG:${escape(j.bezeichnung)};${j.datum}`);
    if (tage[0]) zeilen.push(`X-ANNIVERSARY:${tage[0].datum}`);
    if (k.gruppe?.trim()) zeilen.push(`CATEGORIES:${escape(k.gruppe.trim())}`);
    if (k.notiz?.trim()) zeilen.push(`NOTE:${escape(k.notiz)}`);
    zeilen.push('END:VCARD');
    for (const z of zeilen) aus += falten(z) + '\r\n';
  }
  return aus;
}

/** `JJJJ-MM-TT` aus `JJJJMMTT`, `JJJJ-MM-TT` oder mit Uhrzeit; ohne Jahr (`--MMTT`) `null`. */
function datum(wert: string): string | null {
  const d = wert.trim().slice(0, 10).replace(/-/g, '');
  if (d.length < 8 || !/^\d{8}/.test(d)) return null;
  const [j, m, t] = [Number(d.slice(0, 4)), Number(d.slice(4, 6)), Number(d.slice(6, 8))];
  const probe = new Date(Date.UTC(j, m - 1, t));
  if (probe.getUTCFullYear() !== j || probe.getUTCMonth() !== m - 1 || probe.getUTCDate() !== t) return null;
  return `${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6, 8)}`;
}

/** Werte durch unmaskierte Trenner teilen. */
function teilen(wert: string, trenner: string): string[] {
  const teile: string[] = [];
  let aktuell = '';
  for (let i = 0; i < wert.length; i++) {
    const c = wert[i]!;
    if (c === '\\' && i + 1 < wert.length) {
      aktuell += c + wert[i + 1];
      i++;
    } else if (c === trenner) {
      teile.push(aktuell);
      aktuell = '';
    } else aktuell += c;
  }
  teile.push(aktuell);
  return teile;
}

const leer = (): Entwurf => ({
  name: '', telefon: null, email: null, adresse: null, geburtstag: null, gruppe: null, notiz: null, jahrestage: [],
  telefone: [], emails: [], adressen: [], links: [], beziehungen: [],
});

/** Listen kürzen, prüfen und die Einzelfelder daraus bilden, wie beim Speichern. */
function abschliessen(k: Entwurf): Entwurf {
  const telefone = telefoneAus(k.telefone);
  const emails = emailsAus(k.emails);
  const adressen = adressenAus(k.adressen);
  return { ...k, telefone, emails, adressen, ...einzelfelder({ telefone, emails, adressen }) };
}

export function lesen(text: string): Entwurf[] {
  // Entfalten: eine Zeile, die mit Leerzeichen oder Tab beginnt, gehört zur vorigen.
  const zeilen: string[] = [];
  for (const z of text.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n')) {
    if ((z.startsWith(' ') || z.startsWith('\t')) && zeilen.length) zeilen[zeilen.length - 1] += z.slice(1);
    else zeilen.push(z);
  }
  const ergebnis: Entwurf[] = [];
  let k: Entwurf | null = null;
  let nName = '';
  for (const z of zeilen) {
    const doppel = z.indexOf(':');
    if (doppel <= 0) continue;
    const kopf = z.slice(0, doppel);
    const wert = z.slice(doppel + 1);
    // Gruppenpräfix (`item1.TEL`) und Parameter abschneiden.
    const feld = (kopf.split(';')[0]!.split('.').pop() ?? '').toUpperCase();
    if (feld === 'BEGIN') {
      if (wert.trim().toUpperCase() === 'VCARD') { k = leer(); nName = ''; }
      continue;
    }
    if (feld === 'END') {
      if (wert.trim().toUpperCase() === 'VCARD' && k) {
        const n = (k.name.trim() ? k.name : nName).trim();
        if (n) ergebnis.push(abschliessen({ ...k, name: n.slice(0, 200) }));
      }
      k = null;
      continue;
    }
    if (!k) continue;
    switch (feld) {
      case 'FN': k.name = unescape(wert); break;
      case 'N': {
        const t = teilen(wert, ';').map(unescape);
        nName = [t[1] ?? '', t[0] ?? ''].filter((s) => s.trim()).join(' ');
        break;
      }
      case 'TEL': {
        const w = unescape(wert).trim().slice(0, 50);
        if (w) k.telefone!.push({ art: artAus(kopf, 'TEL'), wert: w });
        break;
      }
      case 'EMAIL': {
        const w = unescape(wert).trim().slice(0, 300);
        if (w) k.emails!.push({ art: artAus(kopf, 'EMAIL'), wert: w });
        break;
      }
      case 'ADR': {
        const t = teilen(wert, ';').map((s) => unescape(s).trim());
        // Postfach;Zusatz;Straße;Ort;Region;PLZ;Land -> "Straße, PLZ Ort"
        const ort = [t[5] ?? '', t[3] ?? ''].filter(Boolean).join(' ');
        const w = [t[2] ?? '', ort].filter(Boolean).join(', ').slice(0, 300);
        if (w) k.adressen!.push({ art: artAus(kopf, 'ADR'), wert: w });
        break;
      }
      case 'URL': {
        const u = sichereUrl(unescape(wert));
        if (u && k.links!.length < 10) k.links!.push({ bezeichnung: '', url: u });
        break;
      }
      case 'X-SAGANTA-BEZIEHUNG': {
        const t = teilen(wert, ';').map((s) => unescape(s).trim());
        if (t[0] && t[1]) k.beziehungen!.push({ art: t[0].slice(0, 60), kontakt_id: null, name: t[1].slice(0, 200) });
        break;
      }
      case 'BDAY': { const d = datum(wert); if (d) k.geburtstag = d; break; }
      case 'X-SAGANTA-JAHRESTAG': {
        const t = teilen(wert, ';').map(unescape);
        const d = t[1] ? datum(t[1]) : null;
        const neu: Jahrestag | null = d && t[0]?.trim() ? { bezeichnung: t[0].trim(), datum: d } : null;
        if (neu && !k.jahrestage.some((j) => j.bezeichnung === neu.bezeichnung && j.datum === neu.datum)) k.jahrestage.push(neu);
        break;
      }
      case 'X-ANNIVERSARY':
      case 'ANNIVERSARY': {
        const d = datum(wert);
        if (d && !k.jahrestage.some((j) => j.datum === d)) k.jahrestage.push({ bezeichnung: 'Jahrestag', datum: d });
        break;
      }
      case 'CATEGORIES': if (!k.gruppe) k.gruppe = unescape(teilen(wert, ',')[0] ?? '').trim().slice(0, 60) || null; break;
      case 'NOTE': k.notiz = unescape(wert).slice(0, 10000); break;
    }
  }
  return ergebnis;
}

/** Gleich, wenn Name (ohne Groß/klein) und vergleichbare Nummer gleich sind, wie beim Einlesen in der App. */
export function schonDa(bekannt: { name: string; telefon: string | null }[], neu: Entwurf, vergleichbar: (n: string) => string): boolean {
  const s = (n: string, t: string | null) => n.trim().toLowerCase() + '\n' + (t ? vergleichbar(t) : '');
  const menge = new Set(bekannt.map((k) => s(k.name, k.telefon)));
  return menge.has(s(neu.name, neu.telefon));
}
