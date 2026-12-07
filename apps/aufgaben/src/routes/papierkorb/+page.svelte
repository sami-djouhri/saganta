<script lang="ts">
  import { enhance } from '$app/forms';
  import { Button, FehlerZustand, Icon, LeerZustand } from '@saganta/ui';
  import type { PageData } from './$types';

  let { data }: { data: PageData } = $props();

  const datum = (iso: string) =>
    new Date(iso).toLocaleDateString('de-DE', { day: 'numeric', month: 'long', timeZone: 'Europe/Berlin' });
</script>

<svelte:head><title>Papierkorb · Saganta Aufgaben</title></svelte:head>

<section class="mx-auto max-w-2xl space-y-4">
  <header class="space-y-1">
    <h1 class="font-display text-2xl">Papierkorb</h1>
    <p class="text-sm text-muted">Gelöschte Aufgaben bleiben 30 Tage hier und kommen mit allem zurück.</p>
  </header>

  {#if data.fehler}
    <FehlerZustand ursache="Der Papierkorb ist gerade nicht abrufbar." />
  {:else if data.eintraege.length === 0}
    <LeerZustand icon="trash" text="Der Papierkorb ist leer." knopf={{ label: 'Zu allen Aufgaben', href: '/alle' }} />
  {:else}
    <ul class="divide-y divide-border rounded-lg border border-border">
      {#each data.eintraege as e (e.id)}
        <li class="flex flex-wrap items-center gap-3 px-4 py-3">
          <div class="min-w-0 flex-1">
            <div class="truncate text-text">{e.titel || 'Ohne Titel'}</div>
            <div class="text-xs text-muted">
              gelöscht am {datum(e.geloescht_am)}, endgültig weg am {datum(e.endgueltig_am)}
            </div>
          </div>
          <form method="POST" action="?/wiederherstellen" use:enhance>
            <input type="hidden" name="korbId" value={e.id} />
            <Button type="submit" variant="ghost" size="sm"><Icon name="rotate-ccw" size={14} /> Zurückholen</Button>
          </form>
          <form method="POST" action="?/endgueltig" use:enhance>
            <input type="hidden" name="korbId" value={e.id} />
            <Button type="submit" variant="ghost" size="sm">Endgültig löschen</Button>
          </form>
        </li>
      {/each}
    </ul>
  {/if}
</section>
