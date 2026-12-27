<script lang="ts">
  import { page } from '$app/stores';
  import { FehlerZustand, LeerZustand } from '@saganta/ui';
  import ZeitleisteListe from '$lib/components/ZeitleisteListe.svelte';
  import type { PageData } from './$types';

  let { data }: { data: PageData } = $props();
  const host = $derived($page.url.host);
  const lage = $derived(data.lage);
  const projektName = (slug: string) => lage?.projekte[slug]?.name ?? slug;
</script>

<h1 class="font-display text-2xl">Zeitleiste</h1>
{#if !lage}
  <FehlerZustand ursache="Die Zeitleiste ist gerade nicht abrufbar." class="mt-4" />
{:else}
  <p class="mt-1 mb-4 text-sm text-muted">
    Termine, Fristen, Meilensteine und Eingeplantes aller Projekte für {lage.tage} Tage; offene Fristen auch, wenn sie überfällig sind.
  </p>
  {#if lage.termine_fehlen}
    <FehlerZustand ursache="Der Kalender antwortet gerade nicht, Fristen und Meilensteine stehen da, Termine fehlen." kompakt class="mb-3" />
  {/if}
  {#if lage.zeitleiste.length === 0}
    <LeerZustand text="Keine Termine und keine Fristen." kompakt />
  {:else}
    <ZeitleisteListe eintraege={lage.zeitleiste} heute={lage.heute} {host} {projektName} zeigeProjekt={() => true} />
  {/if}
{/if}
