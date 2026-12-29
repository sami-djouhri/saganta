<script lang="ts">
  import { goto } from '$app/navigation';
  import KontaktFormular from '#lib/components/KontaktFormular.svelte';
  import { verschluesseltSpeichern } from '#lib/sicht/speichern.ts';
  import { tresor } from '#lib/sicht/tresor.svelte.ts';
  import type { ActionData, PageData } from './$types';

  let { data, form }: { data: PageData; form: ActionData } = $props();

  // Entsperrt verschluesselt der Browser selbst. Gesperrt geht der Klartext
  // ueber die Formular-Aktion, und der Dienst versiegelt ihn sofort (ohne Karte).
  async function anlegen(fd: FormData): Promise<string | null> {
    try {
      const neu = await verschluesseltSpeichern(fd, null);
      await goto(`/k/${neu.id}`);
      return null;
    } catch (e) {
      return e instanceof Error ? e.message : 'Speichern fehlgeschlagen.';
    }
  }
</script>

<svelte:head><title>Neuer Kontakt · Saganta Kontakte</title></svelte:head>

<div class="max-w-2xl space-y-5">
  <header>
    <a href="/" class="text-sm text-muted hover:text-text">← Kontakte</a>
    <h1 class="font-display text-3xl leading-tight">Neuer Kontakt</h1>
  </header>
  {#if form?.fehler}
    <p class="rounded-lg border border-fehler/40 bg-fehler/10 px-3 py-2 text-sm">{form.fehler}</p>
  {/if}
  {#if tresor.eingerichtet && !tresor.offen}
    <p class="rounded-lg border border-border px-3 py-2 text-sm text-muted">
      Gesperrt: der Kontakt wird beim Speichern sofort verschlüsselt, den Punkt auf der Karte gibt es erst nach dem
      nächsten Speichern im entsperrten Zustand.
    </p>
  {/if}
  <KontaktFormular gruppen={data.gruppen} aktion="" knopf="Anlegen" abfangen={tresor.offen ? anlegen : null} />
</div>
