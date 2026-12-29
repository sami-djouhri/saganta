<script lang="ts">
  import { enhance } from '$app/forms';
  import { Button, FehlerZustand, Icon, LeerZustand } from '@saganta/ui';
  import { anzeigeName, datumLang } from '#lib/anzeige.ts';
  import { ansicht } from '#lib/sicht/kontakt.ts';
  import { tresor } from '#lib/sicht/tresor.svelte.ts';
  import type { ActionData, PageData } from './$types';

  let { data, form }: { data: PageData; form: ActionData } = $props();

  $effect(() => {
    if (tresor.offen) void tresor.alleOeffnen(data.kontakte.map((k) => k.chiffre));
  });
  const kontakte = $derived(data.kontakte.map((k) => ansicht(k, k.chiffre ? tresor.klar[k.chiffre] : null)));
  // Rueckgaengig direkt nach dem Loeschen: dieselbe Leiste wie in den anderen Apps.
  const frisch = $derived(kontakte.find((k) => k.id === data.geloescht) ?? null);
</script>

<svelte:head><title>Papierkorb · Saganta Kontakte</title></svelte:head>

<div class="max-w-2xl space-y-5">
  <header>
    <p class="font-mono text-xs uppercase tracking-widest text-muted">Saganta · Kontakte</p>
    <h1 class="font-display text-3xl leading-tight">Papierkorb</h1>
    <p class="mt-1 text-sm text-muted">Gelöschte Kontakte bleiben 30 Tage, dann sind sie endgültig weg.</p>
  </header>

  {#if frisch}
    <form method="POST" action="?/wiederherstellen" use:enhance class="flex items-center gap-3 rounded-lg border border-border-stark bg-surface-2 px-3 py-2 text-sm">
      <input type="hidden" name="id" value={frisch.id} />
      <span class="flex-1">„{frisch.name}“ liegt im Papierkorb.</span>
      <Button type="submit" variant="ghost" size="sm"><Icon name="rotate-ccw" size={14} /> Rückgängig</Button>
    </form>
  {/if}

  {#if data.fehler}
    <FehlerZustand ursache={data.fehler} href="/papierkorb" />
  {/if}
  {#if form && 'fehler' in form}
    <p class="rounded-lg border border-fehler/40 bg-fehler/10 px-3 py-2 text-sm">{form.fehler}</p>
  {/if}
  {#if form && 'zurueck' in form}
    <p class="rounded-lg border border-erfolg/40 bg-erfolg/10 px-3 py-2 text-sm">
      {form.zurueck ? `„${form.zurueck}“ ist zurück.` : 'Der Kontakt ist zurück.'}
    </p>
  {/if}

  {#if kontakte.length === 0 && !data.fehler}
    <LeerZustand icon="trash" text="Der Papierkorb ist leer." knopf={{ label: 'Zu den Kontakten', href: '/' }} />
  {:else}
    <ul class="divide-y divide-border rounded-xl border border-border">
      {#each kontakte as k (k.id)}
        <li class="flex items-center gap-3 px-4 py-3">
          <span class="min-w-0 flex-1">
            <span class="block truncate font-medium">{anzeigeName(k)}</span>
            <span class="block text-xs text-muted">gelöscht am {datumLang(k.geloescht_am)}</span>
          </span>
          <form method="POST" action="?/wiederherstellen" use:enhance>
            <input type="hidden" name="id" value={k.id} />
            <Button type="submit" variant="ghost" size="sm">Wiederherstellen</Button>
          </form>
          <form method="POST" action="?/endgueltig" use:enhance>
            <input type="hidden" name="id" value={k.id} />
            <button type="submit" class="text-sm text-muted hover:text-fehler">Endgültig löschen</button>
          </form>
        </li>
      {/each}
    </ul>
  {/if}
</div>
