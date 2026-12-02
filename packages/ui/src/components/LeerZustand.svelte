<script lang="ts">
  import type { Snippet } from 'svelte';
  import Icon from './Icon.svelte';

  interface Knopf {
    label: string;
    href?: string;
    onclick?: () => unknown;
  }

  interface Props {
    /** Genau ein Satz. */
    text: string;
    /** Der eine naechste Schritt, falls es einen gibt. */
    knopf?: Knopf;
    /** Sinnbild aus Icon.svelte, Vorgabe ein leerer Kreis. */
    icon?: string;
    kompakt?: boolean;
    class?: string;
    children?: Snippet;
  }

  let { text, knopf, icon = 'circle', kompakt = false, class: klass = '', children }: Props = $props();

  const knopfKlasse =
    'inline-flex h-10 max-md:h-11 items-center justify-center gap-2 rounded-md border border-border-stark px-4 text-sm font-medium text-text transition-colors duration-fast ease-saganta hover:bg-surface-2 hover:text-akzent-stark';
</script>

{#if kompakt}
  <p class="text-sm text-muted {klass}">
    {text}
    {#if knopf}
      {#if knopf.href}
        <a href={knopf.href} class="ml-1 underline underline-offset-2 hover:text-text">{knopf.label}</a>
      {:else}
        <button type="button" onclick={knopf.onclick} class="ml-1 underline underline-offset-2 hover:text-text"
          >{knopf.label}</button
        >
      {/if}
    {/if}
  </p>
{:else}
  <div class="flex flex-col items-center gap-3 px-4 py-10 text-center {klass}">
    <span class="grid size-10 place-items-center rounded-lg bg-surface-2 text-muted" aria-hidden="true">
      <Icon name={icon} size={18} />
    </span>
    <p class="max-w-sm text-sm text-muted">{text}</p>
    {#if children}
      {@render children()}
    {:else if knopf}
      {#if knopf.href}
        <a href={knopf.href} class={knopfKlasse}>{knopf.label}</a>
      {:else}
        <button type="button" onclick={knopf.onclick} class={knopfKlasse}>{knopf.label}</button>
      {/if}
    {/if}
  </div>
{/if}
