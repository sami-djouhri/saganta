import { readdir, readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { DOWNLOADS_DIR as DOWNLOADS_DIR_ENV } from '$app/env/private';
import { artefaktPlattformen, downloadsFuer, type Platform } from '#lib/catalog.ts';
import type { PageServerLoad } from './$types';

const DOWNLOADS_DIR = DOWNLOADS_DIR_ENV || '/app/downloads';

/** Was ein Release-Skript je App und Plattform als `<name>.json` ablegt. */
export interface ReleaseManifest {
  app: string;
  /**
   * Zielplattform des Artefakts.
   *
   * Fehlt das Feld, gilt `android`. Die vier Android-Manifeste im Volume
   * sind aelter als dieses Feld und tragen es nicht; ein Abbruch haette sie
   * stillschweigend von der Seite genommen.
   */
  platform?: string;
  versionCode?: number;
  versionName: string;
  /** Dateiname des Artefakts, relativ zu `/downloads/`. */
  apkUrl?: string;
  datei?: string;
  sha256: string;
  size: number;
  changelog?: string;
  publishedAt?: string;
}

/** Artefakte je Plattform, Schluessel ist der Release-Name der App. */
export type ReleaseIndex = Partial<Record<Platform, Record<string, ReleaseManifest>>>;

async function manifesteLesen(): Promise<ReleaseIndex> {
  const releases: ReleaseIndex = {};
  let files: string[];
  try {
    files = await readdir(DOWNLOADS_DIR);
  } catch {
    return releases; // Kein Downloads-Volume gemountet.
  }
  for (const file of files) {
    if (!file.endsWith('.json')) continue;
    try {
      const raw = await readFile(join(DOWNLOADS_DIR, file), 'utf-8');
      const manifest = JSON.parse(raw) as ReleaseManifest;
      if (!manifest?.app || !manifest?.versionName) continue;
      const plattform = (manifest.platform ?? 'android') as Platform;
      if (!artefaktPlattformen.includes(plattform)) continue;
      (releases[plattform] ??= {})[manifest.app] = manifest;
    } catch {
      // Ein kaputtes Manifest darf die ganze Seite nicht mitnehmen.
    }
  }
  return releases;
}

export const load: PageServerLoad = async ({ url }) => {
  return { releases: await manifesteLesen(), apps: downloadsFuer(url.host) };
};
