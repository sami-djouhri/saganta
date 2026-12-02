<script lang="ts">
  import { invalidateAll } from '$app/navigation';
  import Icon from './Icon.svelte';

  interface Props {
    /** Ein Satz: was nicht geklappt hat und warum. */
    ursache: string;
    erneut?: () => unknown;
    href?: string;
    /** Innerhalb eines Abschnitts: eine Zeile statt Kasten. */
    kompakt?: boolean;
    class?: string;
  }

  let { ursache, erneut, href, kompakt = false, class: klass = '' }: Props = $props();

  let laeuft = $state(false);

  async function nochmal() {
    if (laeuft) return;
    laeuft = true;
    try {
      await (erneut ?? invalidateAll)();
    } finally {
      laeuft = false;
    }
  }

  const knopfKlasse =
    'inline-flex shrink-0 items-center gap-1.5 rounded-md border border-fehler/60 px-3 text-sm font-medium text-fehler transition-colors duration-fast ease-saganta hover:bg-fehler/10 disabled:opacity-60';
</script>

<div
  role="alert"
  class="{kompakt
    ? 'flex flex-wrap items-center gap-x-3 gap-y-1 text-sm'
    : 'flex flex-wrap items-center gap-3 rounded-lg border border-fehler/40 bg-fehler/5 px-4 py-3'} {klass}"
>
  <!-- min-w-56: darunter rutscht der Knopf in die naechste Zeile, statt den
       Satz am Handy auf eine Spalte von drei Woertern zu quetschen. -->
  <span class="flex min-w-56 flex-1 items-start gap-2 text-fehler">
    <span class="mt-0.5 shrink-0"><Icon name="alert-triangle" size={16} /></span>
    <span class="min-w-0 text-text">{ursache}</span>
  </span>
  {#if href}
    <a {href} class="{knopfKlasse} {kompakt ? 'h-8 max-md:h-11' : 'h-9 max-md:h-11'}">
      <Icon name="refresh-cw" size={14} />Erneut versuchen
    </a>
  {:else}
    <button
      type="button"
      onclick={nochmal}
      disabled={laeuft}
      class="{knopfKlasse} {kompakt ? 'h-8 max-md:h-11' : 'h-9 max-md:h-11'}"
    >
      <span class={laeuft ? 'animate-spin' : ''}><Icon name="refresh-cw" size={14} /></span>Erneut versuchen
    </button>
  {/if}
</div>
