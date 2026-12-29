import { chiffreOeffnen, chiffreSchreiben, type Schluessel } from '#lib/sicht/krypto.ts';

export const KANTE = 256;

/** Seitenmaße nach dem Verkleinern: längste Kante höchstens `kante`, nie vergrößern. */
export function zielmass(b: number, h: number, kante = KANTE): { b: number; h: number } {
  const f = Math.min(1, kante / Math.max(b, h, 1));
  return { b: Math.max(1, Math.round(b * f)), h: Math.max(1, Math.round(h * f)) };
}

/** Eine Bilddatei zu Base64-JPEG mit höchstens `KANTE` px. */
export async function verkleinern(datei: Blob): Promise<string> {
  const quelle = await createImageBitmap(datei);
  const { b, h } = zielmass(quelle.width, quelle.height);
  const leinwand = document.createElement('canvas');
  leinwand.width = b;
  leinwand.height = h;
  const ctx = leinwand.getContext('2d');
  if (!ctx) throw new Error('Kein Zeichenbereich im Browser.');
  ctx.drawImage(quelle, 0, 0, b, h);
  quelle.close();
  return leinwand.toDataURL('image/jpeg', 0.85).replace(/^data:image\/jpeg;base64,/, '');
}

/** MIME-Art aus den ersten Bytes (JPEG oder PNG). */
export function bildArt(b64: string): string {
  return b64.startsWith('iVBOR') ? 'image/png' : 'image/jpeg';
}

const zwischen = new Map<string, string>();

/** Das Bild als data-URL; `null`, wenn keins da ist oder es gesperrt ist. */
export async function bildHolen(id: string, stand: string, schluessel: Schluessel | null): Promise<string | null> {
  const merk = `${id}:${stand}`;
  const schon = zwischen.get(merk);
  if (schon) return schon;
  const r = await fetch(`/api/kontakte/${encodeURIComponent(id)}/bild`, { headers: { Accept: 'application/json' } });
  if (!r.ok) return null;
  const d = (await r.json()) as { bild: string | null; chiffre: string | null };
  let b64 = d.bild;
  if (!b64 && d.chiffre) {
    if (!schluessel) return null;
    b64 = (await chiffreOeffnen<{ bild?: string }>(d.chiffre, schluessel)).bild ?? null;
  }
  if (!b64) return null;
  const url = `data:${bildArt(b64)};base64,${b64}`;
  zwischen.set(merk, url);
  return url;
}

/** Ein Bild setzen; bei verschlüsseltem Kontakt verschlüsselt. Gibt den neuen `bild_stand` zurück. */
export async function bildSetzen(id: string, b64: string, schluessel: Schluessel | null): Promise<string | null> {
  const rumpf = schluessel ? { chiffre: await chiffreSchreiben({ bild: b64 }, schluessel) } : { bild: b64 };
  const r = await fetch(`/api/kontakte/${encodeURIComponent(id)}/bild`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(rumpf),
  });
  if (!r.ok) throw new Error((await r.text().catch(() => '')) || `Fehler ${r.status}`);
  return ((await r.json()) as { bild_stand: string | null }).bild_stand;
}

export async function bildEntfernen(id: string): Promise<void> {
  const r = await fetch(`/api/kontakte/${encodeURIComponent(id)}/bild`, { method: 'DELETE' });
  if (!r.ok) throw new Error(`Fehler ${r.status}`);
}
