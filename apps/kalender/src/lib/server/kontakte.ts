import { KONTAKTE_API_BASE_URL, SAGANTA_BACKEND_SECRET } from '$app/env/private';
import { issueBackendToken, type SagantaUser } from '@saganta/auth';
import type { KontaktVerweis, VerweiseNachRef } from '#lib/kontaktverweise.ts';

function istVerweis(v: unknown): v is KontaktVerweis {
  const k = v as KontaktVerweis;
  return typeof k?.id === 'string' && typeof k?.privat === 'boolean' && typeof k?.name === 'string';
}

export async function ladeKontaktVerweise(user: SagantaUser, fetcher: typeof fetch): Promise<VerweiseNachRef> {
  const secret = SAGANTA_BACKEND_SECRET;
  const basis = KONTAKTE_API_BASE_URL;
  if (!secret || !basis) return {};
  const token = issueBackendToken({ user, secret, audience: 'kontakte-api', ttlSeconds: 60 });
  try {
    const res = await fetcher(`${basis.replace(/\/$/, '')}/api/verweise/termine`, {
      headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' },
      signal: AbortSignal.timeout(3000),
    });
    if (!res.ok) {
      console.warn(`Kontakte am Termin nicht abrufbar: kontakte-api antwortet ${res.status}`);
      return {};
    }
    const roh = (await res.json()) as unknown;
    if (!roh || typeof roh !== 'object' || Array.isArray(roh)) return {};
    const ergebnis: VerweiseNachRef = {};
    for (const [ref, liste] of Object.entries(roh as Record<string, unknown>)) {
      if (Array.isArray(liste)) {
        const gut = liste.filter(istVerweis);
        if (gut.length > 0) ergebnis[ref] = gut;
      }
    }
    return ergebnis;
  } catch (err) {
    console.warn(`Kontakte am Termin nicht abrufbar: ${String(err)}`);
    return {};
  }
}
