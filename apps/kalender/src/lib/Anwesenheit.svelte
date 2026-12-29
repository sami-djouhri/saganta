<script lang="ts">
  import { enhance } from '$app/forms';
  import type { AnwesenheitsFrage } from '#lib/anwesenheit.ts';

  interface Props {
    frage?: AnwesenheitsFrage | null;
    getan?: string[];
  }
  let { frage = null, getan = [] }: Props = $props();

  const knopf = 'rounded-lg border border-border-stark px-3 py-1 text-xs hover:bg-surface-2';
</script>

{#if frage}
  <section class="space-y-2 rounded-xl border border-border bg-surface-2/40 p-4" aria-labelledby="anwesenheit-titel">
    <h3 id="anwesenheit-titel" class="font-mono text-xs uppercase tracking-wider text-muted">Zuhause</h3>
    <p class="text-sm">{frage.text}</p>
    <form method="POST" action="?/anwesenheit" use:enhance class="flex flex-wrap gap-2">
      <input type="hidden" name="art" value={frage.art} />
      <input type="hidden" name="ankunft" value={frage.ankunft ?? ''} />
      {#each frage.antworten as a (a.wert)}
        <button type="submit" name="antwort" value={a.wert} class={knopf}>{a.text}</button>
      {/each}
    </form>
  </section>
{:else if getan.length}
  <section class="rounded-xl border border-border bg-surface-2/40 p-4 text-sm" aria-live="polite">
    {#each getan as zeile}<p>{zeile}</p>{/each}
  </section>
{/if}
