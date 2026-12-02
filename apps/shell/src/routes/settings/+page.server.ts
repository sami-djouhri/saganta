import { env } from '$env/dynamic/private';
import { error, fail, redirect } from '@sveltejs/kit';
import {
  backendSecret,
  shellApiFetch,
  shellApiToken,
  type ShellApiSettings,
} from '$lib/shell-api';
import type { Actions, PageServerLoad } from './$types';

const LOCALES = new Set(['de-DE', 'en-US']);

export const load: PageServerLoad = async ({ locals, fetch }) => {
  if (!locals.user) throw redirect(303, '/login?next=/settings');
  if (!env.SHELL_API_BASE_URL) {
    throw error(503, 'shell-api ist nicht konfiguriert (SHELL_API_BASE_URL fehlt).');
  }

  const token = shellApiToken(locals.user, backendSecret());
  const settings = await shellApiFetch<ShellApiSettings>(
    env.SHELL_API_BASE_URL,
    '/api/settings',
    token,
    fetch,
  );

  return { settings };
};

export const actions: Actions = {
  save: async ({ request, locals, fetch }) => {
    if (!locals.user) return fail(401, { error: 'no session' });
    if (!env.SHELL_API_BASE_URL) return fail(503, { error: 'shell-api not configured' });

    const data = await request.formData();
    const locale = String(data.get('locale') ?? '');
    if (!LOCALES.has(locale)) return fail(400, { error: `Unbekanntes Locale: ${locale}` });

    const token = shellApiToken(locals.user, backendSecret());
    try {
      await shellApiFetch<ShellApiSettings>(
        env.SHELL_API_BASE_URL,
        '/api/settings',
        token,
        fetch,
        {
          method: 'PATCH',
          body: JSON.stringify({ locale }),
          headers: { 'Content-Type': 'application/json' },
        },
      );
    } catch (err) {
      return fail(502, { error: String(err) });
    }

    throw redirect(303, '/settings?ok=1');
  },

};
