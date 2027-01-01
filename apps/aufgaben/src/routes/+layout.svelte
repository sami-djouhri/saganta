<script lang="ts">
  import '../app.css';
  import {
    TopBar,
    UpdateBanner,
    CommandPalette,
    buildAppCommands,
    AppRahmen,
    RueckgaengigLeiste,
  } from '@saganta/ui';
  import { invalidateAll } from '$app/navigation';
  import { page } from '$app/state';
  import { APP_ID, APP_NAME, NAV } from '#lib/meta.ts';
  import FokusBand from '#lib/components/FokusBand.svelte';
  import type { LayoutData } from './$types';

  interface Props {
    children: import('svelte').Snippet;
    data: LayoutData;
  }
  let { children, data }: Props = $props();

  let verborgen = $state<number | null>(null);
  const korbId = $derived((page.form as { korbId?: number | null } | null)?.korbId ?? null);
  const leisteText = $derived(korbId !== null && korbId !== verborgen ? 'Aufgabe gelöscht' : null);

  async function zurueckholen(): Promise<void> {
    const fd = new FormData();
    fd.set('korbId', String(korbId));
    const antwort = await fetch('/?/wiederherstellen', {
      method: 'POST',
      body: fd,
      headers: { 'x-sveltekit-action': 'true' },
    });
    const erg = await antwort.json().catch(() => ({}));
    if (!antwort.ok || erg.type === 'failure') throw new Error(erg?.data ? 'Dienst antwortet nicht' : `HTTP ${antwort.status}`);
    await invalidateAll();
  }
</script>

<UpdateBanner />
<div class="min-h-dvh bg-surface text-text">
  {#if data.user}
    <TopBar app={APP_NAME} user={data.user} currentAppId={APP_ID} host={data.host}>
      {#snippet actions()}
        <CommandPalette commands={buildAppCommands(APP_ID, data.host)} />
      {/snippet}
    </TopBar>
    <FokusBand />

    <AppRahmen nav={NAV} pfad={page.url.pathname}>
      {@render children()}
    </AppRahmen>
    <RueckgaengigLeiste text={leisteText} aktion={zurueckholen} weg={() => (verborgen = korbId)} />
  {:else}
    <main id="main" tabindex="-1" class="mx-auto max-w-md px-6 py-24 text-center outline-none">
      <h1 class="font-display text-2xl">Saganta {APP_NAME}</h1>
      <p class="mt-2 text-muted">Bitte anmelden, um fortzufahren.</p>
      <a
        href="/"
        class="mt-6 inline-block rounded-md border border-border px-4 py-2 text-sm hover:text-text"
        >Zur Anmeldung</a
      >
    </main>
  {/if}
</div>
