import adapter from '@sveltejs/adapter-node';
import { sveltekit } from '@sveltejs/kit/vite';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vite';

// SvelteKit 3 liest svelte.config.js nicht mehr; die Konfiguration steht im Plugin.
export default defineConfig({
  plugins: [
    tailwindcss(),
    sveltekit({
      preprocess: vitePreprocess(),
      // In-App-Updater: Git-SHA als APP_VERSION (Build-Zeit!) -> _app/version.json,
      // pollInterval -> `updated.current` aus $app/state -> <UpdateBanner> im Layout.
      version: {
        name: process.env.APP_VERSION ?? 'dev',
        pollInterval: 60_000,
      },
      adapter: adapter({ out: 'build' }),
      // Kein zusaetzlich vertrauter Ursprung: die App spricht nur mit sich selbst.
      // Damit der Abgleich stimmt, muss die .env PROTOCOL_HEADER/HOST_HEADER setzen
      // (wie in den anderen Apps), sonst haelt adapter-node den Ursprung fuer
      // http:// und lehnt jedes POST ab.
      csrf: { trustedOrigins: [] },
    }),
  ],
  resolve: {
    dedupe: ['@sveltejs/kit'],
  },
  server: {
    port: 8211,
    strictPort: true,
    host: '127.0.0.1',
  },
});
