import { createBetterAuthHandle } from '@saganta/auth';
import type { Handle } from '@sveltejs/kit/hooks';
import { getAuthConfig } from '#lib/server/auth.ts';

export const handle: Handle = createBetterAuthHandle({
  cfg: getAuthConfig,
  publicPaths: [
    '/',
    '/login',
    '/forgot',
    '/reset',
    '/captcha/challenge', // same-origin PoW-Challenge fürs Captcha-Widget (kein Login)
    '/healthz',
    '/robots.txt',
    '/favicon.ico',
    /^\/downloads\/[^/]+\.(apk|json)$/,
  ],
});
