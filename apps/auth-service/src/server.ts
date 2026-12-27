import { createHmac, randomBytes } from 'node:crypto';
import { createServer, type IncomingMessage } from 'node:http';
import { toNodeHandler } from 'better-auth/node';
import { auth } from './auth.js';

// Audiences, für die native Apps ein Backend-JWT anfordern dürfen.
// lager/mealprep/fitness akzeptieren das gleiche HS256-Backend-JWT (aud=<app>-api,
// gleiches SAGANTA_BACKEND_SECRET) im dualen db.py-Pfad (Bearer neben X-Saganta-Sub).
const MOBILE_AUDIENCES = new Set([
  'news-api',
  'projectdeck-api',
  'kalender-bff',
  'lager-api',
  'mealprep-api',
  'fitness-api',
  'notizen-api',
  'einkaufsliste-api',
  'aufgaben-api',
  'kontakte-api',
  'assistent-api',
  'finanzen-api',
  'postfach-api',
  'medien-api',
]);
const BACKEND_SECRET = process.env.SAGANTA_BACKEND_SECRET ?? '';
if (!BACKEND_SECRET || BACKEND_SECRET === 'change-me') {
  throw new Error(
    '[saganta-auth] FATAL: SAGANTA_BACKEND_SECRET fehlt oder ist unsicherer Default.',
  );
}
const MOBILE_TOKEN_TTL = 3600; // 1h

function b64url(input: string): string {
  return Buffer.from(input).toString('base64url');
}

/**
 * Inline-Spiegel von packages/auth/src/backend-token.ts (issueBackendToken).
 * Bewusst dupliziert: der Auth-Service hängt nicht am @saganta/auth-Workspace-
 * Paket, und ein Dep-Graph-/Dockerfile-Umbau am zentralen IdP wäre teurer als
 * diese paar Zeilen reine node:crypto-HMAC-Logik. Secret + Format sind identisch.
 */
function issueBackendToken(
  user: { sub: string; email: string; name?: string },
  aud: string,
): string {
  const now = Math.floor(Date.now() / 1000);
  const header = b64url(JSON.stringify({ alg: 'HS256', typ: 'JWT' }));
  const claims = b64url(
    JSON.stringify({
      iss: 'saganta',
      sub: user.sub,
      email: user.email,
      name: user.name,
      groups: [],
      aud,
      iat: now,
      exp: now + MOBILE_TOKEN_TTL,
      jti: randomBytes(12).toString('hex'),
    }),
  );
  const signing = `${header}.${claims}`;
  const sig = createHmac('sha256', BACKEND_SECRET).update(signing).digest('base64url');
  return `${signing}.${sig}`;
}

// node http req.headers (Record) → Web Headers für auth.api.getSession.
function toWebHeaders(req: IncomingMessage): Headers {
  const h = new Headers();
  for (const [k, v] of Object.entries(req.headers)) {
    if (Array.isArray(v)) v.forEach((x) => h.append(k, x));
    else if (typeof v === 'string') h.set(k, v);
  }
  return h;
}

// Letzte Verteidigungslinie: unerwartete Rejections loggen statt den Prozess
// stillschweigend zu beenden (idle-DB-Fehler werden bereits am Pool abgefangen).
process.on('unhandledRejection', (reason) => {
  console.error('[saganta-auth] unhandledRejection', reason);
});

const port = Number(process.env.PORT ?? 3000);
const host = process.env.HOST ?? '0.0.0.0';

const authHandler = toNodeHandler(auth);

const server = createServer((req, res) => {
  const url = req.url ?? '/';

  if (url === '/healthz' || url === '/health') {
    res.writeHead(200, { 'content-type': 'application/json' });
    res.end(JSON.stringify({ ok: true, service: 'saganta-auth' }));
    return;
  }

  if (url.startsWith('/api/mobile/token')) {
    const u = new URL(url, `http://${req.headers.host ?? 'localhost'}`);
    const aud = u.searchParams.get('aud') ?? '';
    if (!MOBILE_AUDIENCES.has(aud)) {
      res.writeHead(400, { 'content-type': 'application/json' });
      res.end(JSON.stringify({ error: 'invalid_audience' }));
      return;
    }
    Promise.resolve(auth.api.getSession({ headers: toWebHeaders(req) }))
      .then((session) => {
        if (!session?.user) {
          res.writeHead(401, { 'content-type': 'application/json' });
          res.end(JSON.stringify({ error: 'unauthorized' }));
          return;
        }
        const token = issueBackendToken(
          {
            sub: session.user.id,
            email: session.user.email,
            name: session.user.name ?? undefined,
          },
          aud,
        );
        res.writeHead(200, { 'content-type': 'application/json' });
        res.end(JSON.stringify({ token, aud, expires_in: MOBILE_TOKEN_TTL }));
      })
      .catch((err: unknown) => {
        console.error('[saganta-auth] mobile token error', err);
        if (!res.headersSent) {
          res.writeHead(500, { 'content-type': 'application/json' });
          res.end(JSON.stringify({ error: 'internal' }));
        } else {
          res.end();
        }
      });
    return;
  }

  if (url.startsWith('/api/auth')) {
    // Handler-Fehler abfangen, damit eine einzelne fehlerhafte Anfrage nicht den
    // gesamten Prozess via unhandledRejection mitreißt.
    Promise.resolve(authHandler(req, res)).catch((err: unknown) => {
      console.error('[saganta-auth] handler error', err);
      if (!res.headersSent) {
        res.writeHead(500, { 'content-type': 'application/json' });
        res.end(JSON.stringify({ error: 'internal' }));
      } else {
        res.end();
      }
    });
    return;
  }

  res.writeHead(404, { 'content-type': 'application/json' });
  res.end(JSON.stringify({ error: 'not_found' }));
});

server.listen(port, host, () => {
  // eslint-disable-next-line no-console
  console.log(`[saganta-auth] listening on http://${host}:${port}`);
});
