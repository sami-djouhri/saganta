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
      adapter: adapter({ out: 'build' }),
      csrf: { trustedOrigins: [] },
      // In-App-Updater: Der Deploy stempelt den Git-SHA als APP_VERSION. SvelteKit
      // pollt alle 60 s die _app/version.json und setzt `updated.current` aus
      // $app/state -> das <UpdateBanner> im Root-Layout erscheint. Fallback 'dev'.
      version: {
        name: process.env.APP_VERSION ?? 'dev',
        pollInterval: 60_000,
      },
    }),
  ],
  resolve: {
    dedupe: ['@sveltejs/kit'],
  },
  server: {
    port: 8200,
    strictPort: true,
    host: '127.0.0.1',
  },
});
