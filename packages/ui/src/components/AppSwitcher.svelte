<script lang="ts">
  import { menue } from '../menue';
  import Icon from './Icon.svelte';
  import { appUrl, appsFuer } from '../apps';

  interface Props {
    /** id der aktiven App (hervorgehoben). Undefined = keine Hervorhebung. */
    currentAppId?: string;
    host?: string | null;
  }
  let { currentAppId, host }: Props = $props();

  let apps = $derived(appsFuer(host));

  let open = $state(false);
</script>

<div class="relative" use:menue={{ spalten: 3, setzen: (wert) => (open = wert) }}>
  <!-- Aussen 44 px, innen weiter 32 px. Der Knopf war bis 2026-09-27 genau so
       gross wie sein Kaestchen und traf damit die 44 px nicht, die ein
       Tippziel auf dem Handy braucht. Die Flaeche zu vergroessern haette die
       Leiste klobig gemacht; deshalb waechst nur das Ziel, nicht das Bild. -->
  <button
    type="button"
    onclick={() => (open = !open)}
    class="grid size-11 place-items-center text-muted transition-colors duration-fast ease-saganta hover:text-text"
    aria-haspopup="menu"
    aria-expanded={open}
    aria-label="App-Wechsler"
    title="Apps"
  >
    <span
      class="grid size-8 place-items-center rounded-md border border-border-stark transition-colors duration-fast ease-saganta hover:bg-surface-2"
    >
      <Icon name="layout-grid" size={18} />
    </span>
  </button>

  {#if open}
    <div
      role="menu" aria-label="Saganta-Apps"
      class="absolute left-0 top-full z-40 mt-1.5 w-72 max-w-[calc(100vw-2rem)] overflow-hidden rounded-xl border border-border bg-surface-2 shadow-lg"
    >
      <div class="border-b border-border px-3 py-2 text-xs font-medium uppercase tracking-wider text-muted">
        Saganta-Apps
      </div>
      <div class="grid max-h-[min(70dvh,calc(100dvh-8rem))] grid-cols-3 gap-1 overflow-y-auto p-2">
        {#each apps as app (app.id)}
          <a
            role="menuitem"
            href={appUrl(app, host)}
            class="flex flex-col items-center gap-1.5 rounded-lg px-2 py-3 text-center transition-colors duration-fast ease-saganta hover:bg-surface {app.id ===
            currentAppId
              ? 'bg-accent-500/10 text-akzent font-semibold ring-1 ring-inset ring-current'
              : 'text-muted hover:text-text'}"
            aria-current={app.id === currentAppId ? 'page' : undefined}
            title={app.description}
          >
            <Icon name={app.icon} size={20} />
            <span class="max-w-full text-xs leading-tight [overflow-wrap:anywhere]">{app.name}</span>
          </a>
        {/each}
      </div>
    </div>
  {/if}
</div>
