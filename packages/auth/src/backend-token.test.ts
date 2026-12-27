/**
 * Backend-Token: ES256 je Aussteller neben dem alten HS256 (Aufgabe 732cecc5).
 *
 * Die Backends prüfen mit python-jose (saganta_dienst.aussteller). Hier wird
 * festgehalten, was dort ankommen muss: kid im Kopf, Signatur im JWS-Format r||s
 * (64 Byte, nicht DER), prüfbar mit dem öffentlichen Schlüssel, und ohne eigenen
 * Schlüssel ein HS256-Token wie bisher.
 */

import { createHmac, generateKeyPairSync, verify } from 'node:crypto';
import { describe, expect, it } from 'vitest';
import { issueBackendToken } from './backend-token.js';

const user = { sub: 'nutzer-1', email: 'wer@example.invalid', name: 'Wer', groups: [] };

function paar(kurve = 'prime256v1') {
  const { privateKey, publicKey } = generateKeyPairSync('ec', { namedCurve: kurve });
  return {
    privat: privateKey.export({ type: 'pkcs8', format: 'pem' }).toString(),
    oeffentlich: publicKey,
  };
}

function teile(token: string) {
  const [k = '', n = '', s = ''] = token.split('.');
  return {
    kopf: JSON.parse(Buffer.from(k, 'base64url').toString()),
    nutzlast: JSON.parse(Buffer.from(n, 'base64url').toString()),
    signiert: `${k}.${n}`,
    signatur: Buffer.from(s, 'base64url'),
  };
}

describe('issueBackendToken ES256', () => {
  it('stempelt mit kid und lässt sich mit dem öffentlichen Schlüssel prüfen', () => {
    const { privat, oeffentlich } = paar();
    const t = teile(
      issueBackendToken({ user, secret: 'alt', audience: 'notizen-api', privateKeyPem: privat, kid: 'kalender-bff' }),
    );
    expect(t.kopf).toEqual({ alg: 'ES256', typ: 'JWT', kid: 'kalender-bff' });
    expect(t.nutzlast.aud).toBe('notizen-api');
    expect(t.nutzlast.iss).toBe('saganta');
    expect(t.nutzlast.exp - t.nutzlast.iat).toBe(60);
    expect(t.signatur.length).toBe(64);
    const ok = verify('sha256', Buffer.from(t.signiert), { key: oeffentlich, dsaEncoding: 'ieee-p1363' }, t.signatur);
    expect(ok).toBe(true);
  });

  it('ein fremder Schlüssel prüft nicht', () => {
    const a = paar();
    const b = paar();
    const t = teile(
      issueBackendToken({ user, secret: 'alt', audience: 'notizen-api', privateKeyPem: a.privat, kid: 'kalender-bff' }),
    );
    const ok = verify('sha256', Buffer.from(t.signiert), { key: b.oeffentlich, dsaEncoding: 'ieee-p1363' }, t.signatur);
    expect(ok).toBe(false);
  });

  it('ohne kid kein ES256', () => {
    const { privat } = paar();
    expect(() => issueBackendToken({ user, secret: 'alt', audience: 'x', privateKeyPem: privat })).toThrow(/kid/);
  });

  it('nur P-256', () => {
    const { privat } = paar('secp384r1');
    expect(() =>
      issueBackendToken({ user, secret: 'alt', audience: 'x', privateKeyPem: privat, kid: 'k' }),
    ).toThrow(/P-256/);
  });
});

describe('issueBackendToken HS256 wie bisher', () => {
  it('ohne eigenen Schlüssel HS256 mit dem gemeinsamen Geheimnis', () => {
    const t = teile(issueBackendToken({ user, secret: 'geheim-nur-im-test', audience: 'news-api' }));
    expect(t.kopf.alg).toBe('HS256');
    const erwartet = createHmac('sha256', 'geheim-nur-im-test').update(t.signiert).digest();
    expect(t.signatur.equals(erwartet)).toBe(true);
  });
});
