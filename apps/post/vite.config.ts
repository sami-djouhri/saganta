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
      csrf: { trustedOrigins: [] },
    }),
  ],
  resolve: {
    // Eine kit-Kopie fuer die ganze App. @saganta/auth bringt als Entwicklungs-
    // abhaengigkeit kit 2 mit, solange nicht alle Apps auf kit 3 sind (0d4f5e9e).
    // Ohne dedupe loeste sein `redirect` die kit-2-Klasse auf, kit 3 erkennt die
    // Weiterleitung per instanceof nicht und antwortet mit 500.
    dedupe: ['@sveltejs/kit'],
  },
  server: {
    port: 8206,
    strictPort: true,
    host: '127.0.0.1',
  },
});
