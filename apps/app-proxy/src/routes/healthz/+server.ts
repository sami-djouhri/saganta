import { json } from '@sveltejs/kit';
import { APP_NAME } from '$app/env/private';

export const GET = () => json({ ok: true, app: APP_NAME ?? 'saganta-app-proxy' });
