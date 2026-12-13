<script lang="ts">
  import ZeitStatistik from '$lib/ZeitStatistik.svelte';
  import type { PageData } from './$types';

  interface Props {
    data: PageData;
  }
  let { data }: Props = $props();

  const knopf = 'rounded-lg border border-border-stark px-4 py-2 text-sm text-muted hover:text-text';
</script>

<svelte:head><title>Zeit · Saganta Kalender</title></svelte:head>

<section class="mx-auto max-w-2xl space-y-6 px-4 py-6">
  <header class="flex items-center justify-between gap-3">
    <div>
      <p class="font-mono text-xs uppercase tracking-widest text-muted">Saganta · Kalender</p>
      <h1 class="font-display text-3xl">Zeit</h1>
    </div>
    <div class="flex gap-2">
      <a href="/gewohnheiten" class={knopf}>Gewohnheiten</a>
      <a href="/" class={knopf}>Zurück</a>
    </div>
  </header>

  <ZeitStatistik woche={data.woche} statistik={data.statistik} fehler={data.fehler} />
</section>
