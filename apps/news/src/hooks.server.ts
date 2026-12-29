import { createBetterAuthHandle } from '@saganta/auth';
import type { Handle } from '@sveltejs/kit/hooks';
import { getAuthConfig } from '#lib/server/auth.ts';

export const handle: Handle = createBetterAuthHandle({
  cfg: getAuthConfig,
  publicPaths: [
    '/healthz',
    '/robots.txt',
    '/favicon.ico',
    '/login',
    '/tools/saganta-briefing-player.sh', // Self-Serve-Player-Download
    /^\/briefing\/feed\/[^/]+\.xml$/,
    /^\/briefing\/audio\/(?!today$)[^/]+(\/[^/]+)?$/,
    /^\/briefing\/json\/(?!today$)[^/]+(\/[^/]+)?$/,
  ],
});
