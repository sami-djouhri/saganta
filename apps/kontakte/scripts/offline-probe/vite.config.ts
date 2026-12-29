import { svelte } from '@sveltejs/vite-plugin-svelte';
import tailwindcss from '@tailwindcss/vite';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';

const hier = (p: string) => fileURLToPath(new URL(p, import.meta.url));

export default defineConfig({
  root: hier('.'),
  plugins: [tailwindcss(), svelte()],
  resolve: {
    alias: [
      { find: /^\.\.\/app\.css$/, replacement: hier('./probe.css') },
      { find: '$lib', replacement: hier('../../src/lib') },
      { find: '$app/navigation', replacement: hier('./attrappe-navigation.ts') },
      { find: '$app/stores', replacement: hier('./attrappe-app.ts') },
      { find: '$app/state', replacement: hier('./attrappe-state.ts') },
      { find: '$app/environment', replacement: hier('./attrappe-app.ts') },
      { find: /^\$app\/env$/, replacement: hier('./attrappe-app.ts') },
      { find: '$app/forms', replacement: hier('./attrappe-app.ts') },
      { find: '$env/dynamic/public', replacement: hier('./attrappe-env.ts') },
    ],
  },
});
