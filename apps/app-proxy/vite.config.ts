import adapter from '@sveltejs/adapter-node';
import { sveltekit } from '@sveltejs/kit/vite';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';
import { defineConfig } from 'vite';

// SvelteKit 3 liest svelte.config.js nicht mehr; die Konfiguration steht im Plugin.
export default defineConfig({
  plugins: [
    sveltekit({
      preprocess: vitePreprocess(),
      adapter: adapter({ out: 'build' }),
      // Kein CSRF-Override noetig: proxyHandle beantwortet alle Nicht-/healthz-
      // Pfade selbst (ohne resolve()), daher greift SvelteKits CSRF dort nicht.
      // Die Origin-Pruefung fuer unsafe-Methoden macht createBetterAuthHandle.
    }),
  ],
  resolve: {
    dedupe: ['@sveltejs/kit'],
  },
  server: {
    port: 8205,
    strictPort: true,
    host: '127.0.0.1',
  },
});
