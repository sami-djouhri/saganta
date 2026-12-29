import { createBetterAuthHandle } from '@saganta/auth';
import type { Handle } from '@sveltejs/kit/hooks';
import { getAuthConfig } from '#lib/server/auth.ts';

export const handle: Handle = createBetterAuthHandle({
  cfg: getAuthConfig,
});
