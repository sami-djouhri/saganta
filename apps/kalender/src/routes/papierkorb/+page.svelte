<script lang="ts">
  import { enhance } from '$app/forms';
  import { FehlerZustand, LeerZustand } from '@saganta/ui';
  import type { ActionData, PageData } from './$types';

  let { data, form }: { data: PageData; form: ActionData } = $props();

  const art = { termin: 'Termin', ausnahme: 'ein Tag einer Reihe', abschnitt: 'Reihe ab einem Tag' } as const;
  const datum = (iso: string) =>
    new Date(iso).toLocaleDateString('de-DE', { day: 'numeric', month: 'long', timeZone: 'Europe/Berlin' });
</script>

<svelte:head><title>Papierkorb · Saganta Kalender</title></svelte:head>

<section class="mx-auto max-w-2xl space-y-4 px-4 py-6">
  <header class="space-y-1">
    <a href="/" class="text-sm text-muted hover:text-text">← Kalender</a>
    <h1 class="font-display text-2xl">Papierkorb</h1>
    <p class="text-sm text-muted">Gelöschte Termine bleiben 30 Tage hier, auch Reihen und einzelne Tage daraus.</p>
  </header>

  {#if form?.error}
    <div class="rounded-md border border-fehler/40 bg-fehler/10 px-4 py-2 text-sm text-fehler" role="alert">{form.error}</div>
  {/if}

  {#if data.fehler}
    <FehlerZustand ursache="Der Papierkorb ist gerade nicht abrufbar." />
  {:else if data.eintraege.length === 0}
    <LeerZustand icon="trash" text="Der Papierkorb ist leer." knopf={{ label: 'Zum Kalender', href: '/' }} />
  {:else}
    <ul class="divide-y divide-border rounded-lg border border-border">
      {#each data.eintraege as e (e.id)}
        <li class="flex flex-wrap items-center gap-3 px-4 py-3">
          <div class="min-w-0 flex-1">
            <div class="truncate text-text">{e.titel || 'Ohne Titel'}</div>
            <div class="text-xs text-muted">
              {art[e.art] ?? e.art} · gelöscht am {datum(e.geloescht_am)}, endgültig weg am {datum(e.endgueltig_am)}
            </div>
          </div>
          <form method="POST" action="?/zurueck" use:enhance>
            <input type="hidden" name="korbId" value={e.id} />
            <button type="submit" class="min-h-9 rounded-lg px-3 text-sm font-medium text-akzent hover:bg-white/5">Zurückholen</button>
          </form>
          <form method="POST" action="?/endgueltig" use:enhance>
            <input type="hidden" name="korbId" value={e.id} />
            <button type="submit" class="min-h-9 rounded-lg px-3 text-sm text-muted hover:text-text">Endgültig löschen</button>
          </form>
        </li>
      {/each}
    </ul>
  {/if}
</section>
