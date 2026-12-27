// Attrappe fuer $app/state (Svelte-5-Form von $app/stores).
export const page = { url: new URL(location.href), data: {}, params: {}, form: null, status: 200, error: null };
export const navigating = { from: null, to: null, type: null };
export const updated = { current: false, check: async () => false };
