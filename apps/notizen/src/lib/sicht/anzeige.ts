/**
 * Private Notizen in die Form bringen, die die Oberfläche ohnehin zeigt.
 *
 * Der Dienst liefert private Notizen mit leerem Titel, leerem Ausschnitt und
 * ohne Tags, dazu `privat` und `chiffre`. Diese Datei setzt nach dem
 * Entschlüsseln Titel, Ausschnitt und Tags wieder ein und übernimmt, was der
 * Dienst für private Notizen nicht mehr kann: Suche, Tag-Filter und die
 * `[[Titel]]`-Verweise. Rein und ohne Browser testbar (anzeige.test.ts).
 */
import { TEXT_VERWEIS, verweisSchluessel } from '#lib/markdown.ts';
import type { NotizKlartext } from './krypto';

export const GESPERRT_TITEL = 'Private Notiz (gesperrt)';

/** Erste Zeilen als Vorschau, ohne Markdown-Zeichen; wie `ausschnitt` im Dienst (helfer.py). */
export function ausschnittAus(inhalt: string): string {
  const text = (inhalt ?? '')
    .replace(/^#{1,6}\s*|^[-*+]\s+|^>\s*|`{1,3}/gm, '')
    .replace(/\s+/g, ' ')
    .trim();
  return text.slice(0, 180);
}

interface Privatfaehig {
  privat?: boolean;
  chiffre?: string | null;
  titel: string;
  tags?: string[];
  ausschnitt?: string;
}

/**
 * Eine Notiz mit eingesetztem Klartext. Gesperrt: fester Platzhalter statt
 * leerem Titel, damit die Zeile nicht wie „Ohne Titel“ aussieht.
 */
export function mitKlartext<T extends Privatfaehig>(n: T, klar: Record<string, NotizKlartext>): T & { gesperrt: boolean } {
  if (!n.privat) return { ...n, gesperrt: false };
  const k = n.chiffre ? klar[n.chiffre] : undefined;
  if (!k) return { ...n, titel: GESPERRT_TITEL, ausschnitt: '', tags: [], gesperrt: true };
  return { ...n, titel: k.titel, ausschnitt: ausschnittAus(k.inhalt), tags: k.tags, gesperrt: false };
}

function falten(s: string): string {
  return s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
}

/** Alle Wörter der Suche kommen in Titel, Text oder Tags vor (wie der LIKE-Weg im Dienst). */
export function passtZurSuche(k: NotizKlartext, suche: string): boolean {
  const woerter = falten(suche).split(/\s+/).filter(Boolean);
  if (!woerter.length) return true;
  const heuhaufen = falten(`${k.titel}\n${k.inhalt}\n${k.tags.join(' ')}`);
  return woerter.every((w) => heuhaufen.includes(w));
}

/** Alle gewählten Tags sind gesetzt (ganze Tags, ohne Groß/klein). */
export function passtZuTags(k: NotizKlartext, tags: string[]): boolean {
  const da = new Set(k.tags.map((t) => t.toLowerCase()));
  return tags.every((t) => da.has(t.toLowerCase()));
}

/** Die `[[Titel]]` eines Texts ohne Code, je Titel einmal; wie `text_verweise` im Dienst. */
export function textVerweise(inhalt: string): string[] {
  const ohneCode = (inhalt ?? '').replace(/```[\s\S]*?(```|$)/g, ' ').replace(/`[^`\n]*`/g, ' ');
  const muster = new RegExp(TEXT_VERWEIS.source, 'g');
  const gesehen = new Set<string>();
  const aus: string[] = [];
  for (const t of ohneCode.matchAll(muster)) {
    const titel = (t[1] ?? '').split(/\s+/).filter(Boolean).join(' ');
    if (titel && !gesehen.has(verweisSchluessel(titel))) {
      gesehen.add(verweisSchluessel(titel));
      aus.push(titel);
    }
  }
  return aus;
}

/** Tags wie der Dienst sie speichert (`tags_normalisieren` in util.py). */
export function tagsNormalisieren(roh: string[]): string[] {
  const aus: string[] = [];
  for (const t of roh) {
    const sauber = t.normalize('NFC').trim().toLowerCase().replace(/[,\s]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40);
    if (sauber && !aus.includes(sauber)) aus.push(sauber);
  }
  return aus;
}

interface NetzForm {
  knoten: { id: number; titel: string; privat?: boolean; grad: number; offene_verweise: number; tags?: string[] }[];
  kanten: { a: number; b: number; art: 'verbunden' | 'text' }[];
  offene?: { von: number; titel: string }[];
}

/**
 * Das Gesamtnetz um die privaten Notizen ergänzen: Titel einsetzen und ihre
 * `[[Titel]]`-Kanten ziehen, die der Dienst nicht kennen kann. Grad und
 * offene Verweise werden danach neu gezählt.
 */
export function netzErgaenzen<N extends NetzForm>(
  netz: N,
  privat: { id: number; titel: string; inhalt: string; tags?: string[] }[],
  aufloesen: (titel: string) => number | null,
): N {
  const klar = new Map(privat.map((p) => [p.id, p]));
  const da = new Set(netz.knoten.map((k) => k.id));
  const paar = (x: number, y: number) => (x < y ? `${x}:${y}` : `${y}:${x}`);
  const kanten = [...netz.kanten];
  const vorhanden = new Set(kanten.map((k) => paar(k.a, k.b)));
  const offen = new Map<number, number>();
  const offene = [...(netz.offene ?? [])];
  for (const p of privat) {
    if (!da.has(p.id)) continue;
    for (const t of textVerweise(p.inhalt)) {
      const ziel = aufloesen(t);
      if (ziel === null) {
        offen.set(p.id, (offen.get(p.id) ?? 0) + 1);
        offene.push({ von: p.id, titel: t });
      } else if (ziel !== p.id && da.has(ziel) && !vorhanden.has(paar(p.id, ziel))) {
        vorhanden.add(paar(p.id, ziel));
        kanten.push({ a: p.id, b: ziel, art: 'text' });
      }
    }
  }
  const grad = new Map<number, number>();
  for (const k of kanten) {
    grad.set(k.a, (grad.get(k.a) ?? 0) + 1);
    grad.set(k.b, (grad.get(k.b) ?? 0) + 1);
  }
  return {
    ...netz,
    kanten,
    offene,
    knoten: netz.knoten.map((k) => ({
      ...k,
      titel: k.privat ? (klar.get(k.id)?.titel ?? GESPERRT_TITEL) : k.titel,
      tags: k.privat ? (klar.get(k.id)?.tags ?? []) : (k.tags ?? []),
      grad: grad.get(k.id) ?? 0,
      offene_verweise: k.privat ? (offen.get(k.id) ?? 0) : k.offene_verweise,
    })),
  };
}
