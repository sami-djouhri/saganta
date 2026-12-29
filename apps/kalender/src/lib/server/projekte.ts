import { PROJECTDECK_API_BASE_URL, SAGANTA_BACKEND_SECRET } from '$app/env/private';
import { issueBackendToken, type SagantaUser } from '@saganta/auth';
import type { DeckProjektRoh } from '@saganta/ui';

export async function ladeDeckProjekte(user: SagantaUser, fetcher: typeof fetch): Promise<DeckProjektRoh[]> {
  const secret = SAGANTA_BACKEND_SECRET;
  const basis = PROJECTDECK_API_BASE_URL;
  if (!secret || !basis) return [];
  const token = issueBackendToken({ user, secret, audience: 'projectdeck-api', ttlSeconds: 60 });
  try {
    const res = await fetcher(`${basis.replace(/\/$/, '')}/api/projects`, {
      headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' },
    });
    if (!res.ok) {
      console.warn(`Projekte nicht abrufbar: ProjectDeck antwortet ${res.status}`);
      return [];
    }
    const roh = (await res.json()) as unknown;
    return Array.isArray(roh)
      ? (roh as DeckProjektRoh[]).filter((p) => typeof p?.slug === 'string' && typeof p?.id === 'number')
      : [];
  } catch (err) {
    console.warn(`Projekte nicht abrufbar: ${String(err)}`);
    return [];
  }
}

export async function deckRuf(
  user: SagantaUser,
  fetcher: typeof fetch,
  methode: 'GET' | 'POST',
  pfad: string,
): Promise<unknown> {
  const secret = SAGANTA_BACKEND_SECRET;
  const basis = PROJECTDECK_API_BASE_URL;
  if (!secret || !basis) throw new Error('ProjectDeck nicht eingerichtet');
  const token = issueBackendToken({ user, secret, audience: 'projectdeck-api', ttlSeconds: 60 });
  const res = await fetcher(`${basis.replace(/\/$/, '')}${pfad}`, {
    method: methode,
    headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' },
  });
  if (!res.ok) throw new Error(`ProjectDeck antwortet ${res.status}`);
  return res.status === 204 ? null : res.json();
}
