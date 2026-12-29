import { createHmac, createPrivateKey, randomBytes, sign } from 'node:crypto';
import type { SagantaUser } from './types.js';

interface JwtHeader {
  alg: 'HS256' | 'ES256';
  typ: 'JWT';
  kid?: string | undefined;
}

interface BackendClaims {
  iss: 'saganta';
  sub: string;
  email: string;
  name?: string | undefined;
  groups: string[];
  aud: string;
  iat: number;
  exp: number;
  jti: string;
}

function b64url(buf: Buffer | string): string {
  return Buffer.from(buf).toString('base64url');
}

function b64urlJson(obj: unknown): string {
  return b64url(JSON.stringify(obj));
}

export interface IssueBackendTokenOptions {
  user: SagantaUser;
  /** Altes gemeinsames HS256-Geheimnis; gilt nur, solange kein eigener Schlüssel gesetzt ist. */
  secret: string;
  /**
   * Eigener privater Schlüssel dieses Ausstellers (PEM, EC P-256). Mit ihm stempelt
   * der BFF ES256 und trägt `kid` in den Kopf; die Backends prüfen mit dem
   * öffentlichen Schlüssel aus ihrer Ausstellerdatei (saganta_dienst.aussteller).
   */
  privateKeyPem?: string;
  audience: string;
  /** Lebensdauer in Sekunden. Default: 60s. */
  ttlSeconds?: number;
  /** Optional Key-ID für Rotation. */
  kid?: string | undefined;
}

/**
 * Stellt ein HS256-signiertes Saganta-JWT für nachgelagerte Backends aus.
 * Aufrufer ist ausschließlich der BFF (Server-Side). Niemals client-seitig.
 *
 * Der gleiche Secret muss in saganta-auth-proxy + Sidecars konfiguriert sein,
 * dort wird das Token validiert und gegen den Backend-spezifischen Bearer
 * (z. B. KG_INTERNAL_TOKEN) getauscht.
 */
export function issueBackendToken(opts: IssueBackendTokenOptions): string {
  const now = Math.floor(Date.now() / 1000);
  const claims: BackendClaims = {
    iss: 'saganta',
    sub: opts.user.sub,
    email: opts.user.email,
    name: opts.user.name,
    groups: opts.user.groups,
    aud: opts.audience,
    iat: now,
    exp: now + (opts.ttlSeconds ?? 60),
    jti: randomBytes(12).toString('hex'),
  };
  if (opts.privateKeyPem) {
    // ES256 je Aussteller (Aufgabe 732cecc5). Ohne kid wüsste das Backend nicht,
    // mit welchem öffentlichen Schlüssel es prüfen soll, und nähme das Token nicht an.
    if (!opts.kid) throw new Error('issueBackendToken: ES256 braucht kid (Name des Ausstellers)');
    const key = createPrivateKey(opts.privateKeyPem);
    if (key.asymmetricKeyType !== 'ec' || key.asymmetricKeyDetails?.namedCurve !== 'prime256v1') {
      throw new Error('issueBackendToken: privateKeyPem ist kein EC-P-256-Schlüssel');
    }
    const header: JwtHeader = { alg: 'ES256', typ: 'JWT', kid: opts.kid };
    const signing = `${b64urlJson(header)}.${b64urlJson(claims)}`;
    // JWS verlangt r||s (je 32 Byte), nicht DER: ieee-p1363.
    const sig = sign('sha256', Buffer.from(signing), { key, dsaEncoding: 'ieee-p1363' });
    return `${signing}.${b64url(sig)}`;
  }
  const header: JwtHeader = { alg: 'HS256', typ: 'JWT', kid: opts.kid };
  const signing = `${b64urlJson(header)}.${b64urlJson(claims)}`;
  const sig = createHmac('sha256', opts.secret).update(signing).digest('base64url');
  return `${signing}.${sig}`;
}
