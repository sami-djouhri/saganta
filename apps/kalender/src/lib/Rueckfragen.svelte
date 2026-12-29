<script lang="ts">
  import { enhance } from '$app/forms';
  import { teilMinuten, zeitraumText, type Rueckfrage } from '#lib/rueckfragen.ts';

  interface Props {
    fragen?: Rueckfrage[];
    heute: string;
  }
  let { fragen = [], heute }: Props = $props();

  let teil = $state<{ id: string; minuten: number } | null>(null);

  const knopf = 'rounded-lg border border-border-stark px-3 py-1 text-xs hover:bg-surface-2';
  const feld = 'min-h-9 w-20 rounded-lg border border-border-stark bg-surface px-2 text-sm text-text';
</script>

{#if fragen.length}
  <section class="space-y-3 rounded-xl border border-border bg-surface-2/40 p-4" aria-labelledby="rueckfragen-titel">
    <h3 id="rueckfragen-titel" class="font-mono text-xs uppercase tracking-wider text-muted">Kurz nachgefragt</h3>
    {#each fragen as f (f.session_id)}
      <article class="space-y-2 rounded-lg border border-border bg-surface/60 p-3">
        <p class="text-sm">
          <strong class="font-medium">{f.habit_name}</strong>
          <span class="font-mono text-xs tabular-nums text-muted">{zeitraumText(f, heute)}</span>
          <span class="block text-xs text-muted">{f.grund}. Hat es stattgefunden?</span>
        </p>
        {#if teil?.id === f.session_id}
          {const ok = $derived(teilMinuten(teil.minuten, f))}
          <form
            method="POST"
            action="?/rueckfrage"
            use:enhance={() => async ({ update }) => {
              teil = null;
              await update();
            }}
            class="flex flex-wrap items-end gap-2"
          >
            <input type="hidden" name="session_id" value={f.session_id} />
            <input type="hidden" name="antwort" value="teils" />
            <label class="flex flex-col gap-1 text-xs text-muted">
              Minuten (von {f.minuten})
              <input type="number" name="minuten" min="1" max={f.minuten} bind:value={teil.minuten} class={feld} />
            </label>
            <button type="submit" disabled={ok == null} class="{knopf} disabled:opacity-50">Eintragen</button>
            <button type="button" class={knopf} onclick={() => (teil = null)}>Abbrechen</button>
          </form>
        {:else}
          <form method="POST" action="?/rueckfrage" use:enhance class="flex flex-wrap gap-2">
            <input type="hidden" name="session_id" value={f.session_id} />
            <button type="submit" name="antwort" value="ja" class={knopf}>Ja</button>
            <button type="button" class={knopf} onclick={() => (teil = { id: f.session_id, minuten: f.vorschlag_minuten })}>Teilweise</button>
            <button type="submit" name="antwort" value="nein" class={knopf}>Nein</button>
            <button type="submit" name="antwort" value="unklar" class="{knopf} text-muted">Weiß nicht</button>
          </form>
        {/if}
      </article>
    {/each}
  </section>
{/if}
