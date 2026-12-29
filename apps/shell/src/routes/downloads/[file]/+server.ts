import { DOWNLOADS_DIR as DOWNLOADS_DIR_ENV } from '$app/env/private';
import { error } from '@sveltejs/kit';
import { createReadStream } from 'node:fs';
import { stat } from 'node:fs/promises';
import { Readable } from 'node:stream';
import { join, basename } from 'node:path';
import type { RequestHandler } from './$types';

const DOWNLOADS_DIR = DOWNLOADS_DIR_ENV || '/app/downloads';

// ⚠️ Die Endung wird als ganzes Suffix geprüft, nicht über das letzte `.`.
const CONTENT_TYPES: Record<string, string> = {
  '.apk': 'application/vnd.android.package-archive',
  '.json': 'application/json; charset=utf-8',
};

function suffixVon(name: string): string | undefined {
  return Object.keys(CONTENT_TYPES)
    .filter((s) => name.endsWith(s))
    .sort((a, b) => b.length - a.length)[0];
}

/**
 * Erlaubte Herkuenfte fuer den Cross-Origin-Abruf des Manifests.
 *
 * Der Android-Hinweis in `@saganta/ui` laeuft in den Sub-Apps (kalender.saganta.de,
 * projectdeck.saganta.de) und fragt von dort das Manifest hier ab. Ohne diesen Header
 * blockt der Browser die Antwort und der Hinweis bliebe stumm aus, ohne Fehlermeldung.
 * Die APK braucht das nicht: die holt ein normaler Navigations-Link.
 *
 * Bewusst eine Allowlist statt `*`: das Manifest ist zwar oeffentlich, aber es nennt
 * Pruefsummen und Versionsstaende, die nirgends sonst gebraucht werden.
 */
const ORIGIN_ERLAUBT = /^https:\/\/([a-z0-9-]+\.)?saganta\.(de|home)$/;

export const GET: RequestHandler = async ({ params, request }) => {
  const name = basename(params.file ?? ''); // Path-Traversal neutralisieren
  const ext = suffixVon(name);
  const contentType = ext ? CONTENT_TYPES[ext] : undefined;
  if (!contentType || name !== params.file) {
    throw error(404, 'Nicht gefunden');
  }

  const full = join(DOWNLOADS_DIR, name);
  let size: number;
  try {
    const s = await stat(full);
    if (!s.isFile()) throw new Error('not a file');
    size = s.size;
  } catch {
    throw error(404, 'Nicht gefunden');
  }

  const headers: Record<string, string> = {
    'content-type': contentType,
    'content-length': String(size),
    'cache-control': 'no-cache',
  };
  if (ext !== '.json') {
    // Jedes Binärartefakt wird heruntergeladen, nicht angezeigt (APK).
    headers['content-disposition'] = `attachment; filename="${name}"`;
  } else {
    const origin = request.headers.get('origin');
    if (origin && ORIGIN_ERLAUBT.test(origin)) {
      headers['access-control-allow-origin'] = origin;
      // Ohne Vary wuerde ein Cache die Antwort fuer eine Herkunft an eine andere
      // ausliefern, die gar nicht auf der Liste steht.
      headers['vary'] = 'Origin';
    }
  }

  // Binärsicherer Stream (kein Buffer-als-Body-Mangling).
  const webStream = Readable.toWeb(createReadStream(full)) as unknown as ReadableStream;
  return new Response(webStream, { headers });
};
