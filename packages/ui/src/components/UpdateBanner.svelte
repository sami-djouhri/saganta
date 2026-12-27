<script lang="ts">
  // Zwei Hinweise unten am Rand:
  //  1. Neue Version: `updated.current` aus `$app/state` wird `true`, sobald
  //     der Poller (kit.version.pollInterval der App) eine neue deployte
  //     Version erkennt. Ein Klick laedt die App neu. `$app/state` statt
  //     `$app/stores`: kit 3 hat die Stores gestrichen, kit 2 kennt beide
  //     (seit 2.12), so laeuft das Banner waehrend der Umstellung App fuer
  //     App in beiden.
  //  2. „Was ist neu?": einmal je Fassung der neueste Eintrag aus dem Manifest
  //     der gleichnamigen Android-App (siehe ../neuigkeiten.ts). Dieselbe
  //     Quelle wie in der App, der Text wird nur einmal geschrieben.
  import { onMount } from 'svelte';
  import { updated } from '$app/state';
  import { appAusHost, NEUIGKEITEN_SCHLUESSEL, wasNeuZeigen, type Neuigkeit } from '../neuigkeiten';

  let neu = $state<Neuigkeit | null>(null);
  let schluessel = '';

  function reload() {
    location.reload();
  }

  function gesehen(): number | null {
    try {
      const v = Number.parseInt(localStorage.getItem(schluessel) ?? '', 10);
      return Number.isNaN(v) ? null : v;
    } catch {
      return null;
    }
  }

  function merken(code: number) {
    try {
      localStorage.setItem(schluessel, String(code));
    } catch {
      /* privater Modus: dann kommt der Hinweis eben wieder */
    }
  }

  function schliessen() {
    if (neu) merken(neu.versionCode);
    neu = null;
  }

  onMount(() => {
    const app = appAusHost(location.hostname);
    if (!app) return;
    schluessel = `${NEUIGKEITEN_SCHLUESSEL}:${app}`;
    fetch(`/_saganta/neuigkeiten/${app}.json`, { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((m) => {
        const e = wasNeuZeigen(m, gesehen(), Date.now());
        // Erstbesuch ohne frischen Eintrag: Stand merken, damit erst die naechste Fassung kommt.
        if (!e && gesehen() === null && m && typeof m.versionCode === 'number') merken(m.versionCode);
        neu = e;
      })
      .catch(() => {
        /* ohne Manifest kein Hinweis */
      });
  });
</script>

{#if updated.current}
  <div
    role="status"
    aria-live="polite"
    class="fixed inset-x-0 bottom-0 z-[1000] flex justify-center px-4 pb-[max(1rem,env(safe-area-inset-bottom))]"
  >
    <div
      class="flex items-center gap-3 rounded-lg border border-accent-400 bg-surface-2 px-4 py-3 shadow-lg"
    >
      <span class="text-sm text-text">Neue Version verfügbar</span>
      <button
        type="button"
        onclick={reload}
        class="rounded-md bg-accent-500 px-3 py-1.5 text-sm font-semibold text-accent-ink transition-colors hover:bg-accent-400"
      >
        Jetzt aktualisieren
      </button>
    </div>
  </div>
{:else if neu}
  <div
    role="dialog"
    aria-label="Was ist neu?"
    class="fixed inset-x-0 bottom-0 z-[1000] flex justify-center px-4 pb-[max(1rem,env(safe-area-inset-bottom))]"
  >
    <div class="flex max-w-xl flex-col gap-2 rounded-lg border border-accent-400 bg-surface-2 px-4 py-3 shadow-lg">
      <strong class="text-sm text-text">Was ist neu in {neu.versionName}?</strong>
      <p class="max-h-60 overflow-y-auto whitespace-pre-line text-sm text-muted">{neu.text}</p>
      <div class="flex justify-end">
        <button
          type="button"
          onclick={schliessen}
          class="rounded-md bg-accent-500 px-3 py-1.5 text-sm font-semibold text-accent-ink transition-colors hover:bg-accent-400"
        >
          Alles klar
        </button>
      </div>
    </div>
  </div>
{/if}
