<script lang="ts">
  import { FehlerZustand, ursacheVon } from '@saganta/ui';
  import GewohnheitenListe from '$lib/GewohnheitenListe.svelte';
  import Zeitbudget from '$lib/Zeitbudget.svelte';
  import type { ActionData, PageData } from './$types';

  interface Props {
    data: PageData;
    form: ActionData;
  }
  let { data, form }: Props = $props();
</script>

<svelte:head><title>Gewohnheiten · Saganta Kalender</title></svelte:head>

<section class="mx-auto max-w-2xl space-y-6 px-4 py-6">
  <header class="flex items-center justify-between gap-3">
    <div>
      <p class="font-mono text-xs uppercase tracking-widest text-muted">Saganta · Kalender</p>
      <h1 class="font-display text-3xl">Gewohnheiten</h1>
    </div>
    <div class="flex gap-2">
      <a href="/zeit" class="rounded-lg border border-border-stark px-4 py-2 text-sm text-muted hover:text-text">Zeit</a>
      <a href="/lernen" class="rounded-lg border border-border-stark px-4 py-2 text-sm text-muted hover:text-text">Lernen</a>
      <a href="/" class="rounded-lg border border-border-stark px-4 py-2 text-sm text-muted hover:text-text">Zurück</a>
    </div>
  </header>

  <p class="text-sm text-muted">
    Der Kalender legt die Sitzungen selbst in freie Zeit, zuerst in die Wunschzeit.
    Jede Änderung plant die nächsten Wochen neu. Lernen und Prüfungen stehen unter
    <a href="/lernen" class="text-akzent hover:underline">Lernen</a>.
  </p>

  {#if data.fehler}
    <FehlerZustand ursache={ursacheVon(data.fehler, 'Der Kalender-Dienst')} />
  {/if}
  {#if form?.gespeichert}
    <p class="text-sm text-erfolg">{form.gespeichert}: gespeichert.</p>
  {/if}

  {#if !data.fehler}
    <!-- Ueber allen Gewohnheiten, auch denen fuers Lernen: die Woche wird als Ganzes verteilt. -->
    <Zeitbudget />
  {/if}

  <GewohnheitenListe gewohnheiten={data.gewohnheiten} quellen={data.quellen} {form} fehler={data.fehler} />
</section>
