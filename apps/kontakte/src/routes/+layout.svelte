<script lang="ts">
  import '../app.css';
  import { TopBar, UpdateBanner, CommandPalette, buildAppCommands, AppRahmen } from '@saganta/ui';
  import { page } from '$app/state';
  import { APP_ID, APP_NAME, NAV } from '#lib/meta.ts';
  import SichtLeiste from '#lib/components/SichtLeiste.svelte';
  import type { LayoutData } from './$types';

  interface Props {
    children: import('svelte').Snippet;
    data: LayoutData;
  }
  let { children, data }: Props = $props();
</script>

<UpdateBanner />
<div class="min-h-dvh bg-surface text-text">
  {#if data.user}
    <TopBar app={APP_NAME} user={data.user} currentAppId={APP_ID} host={data.host}>
      {#snippet actions()}
        <CommandPalette commands={buildAppCommands(APP_ID, data.host)} />
      {/snippet}
    </TopBar>

    <AppRahmen nav={NAV} pfad={page.url.pathname}>
      <div class="mb-4 flex flex-col gap-2"><SichtLeiste host={data.host} /></div>
      {@render children()}
    </AppRahmen>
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
