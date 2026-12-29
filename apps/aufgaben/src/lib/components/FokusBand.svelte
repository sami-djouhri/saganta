<script lang="ts">
  import { enhance } from '$app/forms';
  import { Icon } from '@saganta/ui';
  import { RUECKFRAGE_AB_MS, gesamtMs, minutenFuerDauer, uhrText } from '#lib/fokus.ts';
  import { fokus } from '#lib/fokus-speicher.svelte.ts';

  let jetzt = $state(Date.now());
  $effect(() => {
    if (!fokus.aktiv || fokus.aktiv.laeuftSeitMs === null) return;
    const t = setInterval(() => (jetzt = Date.now()), 1000);
    return () => clearInterval(t);
  });
  const ms = $derived(fokus.aktiv ? gesamtMs(fokus.aktiv, jetzt) : 0);
  const laeuft = $derived(fokus.aktiv?.laeuftSeitMs !== null && fokus.aktiv !== null);
</script>

{#if fokus.aktiv}
  {const f = $derived(fokus.aktiv)}
  <div
    class="sticky top-0 z-40 flex items-center gap-3 border-b border-accent-500/40 bg-surface-2/95 px-4 py-2 backdrop-blur"
    role="status"
  >
    <span class="font-mono text-xs uppercase tracking-widest text-akzent">Fokus</span>
    <span class="min-w-0 flex-1 truncate text-sm">{f.titel}</span>
    <span class="font-mono text-sm tabular-nums {laeuft ? 'text-akzent' : 'text-muted'}">{uhrText(ms)}</span>
    <button
      type="button"
      onclick={() => (laeuft ? fokus.pause() : fokus.weiter())}
      class="rounded-full border border-border-stark px-3 py-1.5 text-sm text-muted hover:text-text"
      >{laeuft ? 'Pause' : 'Weiter'}</button
    >
    <form
      method="POST"
      action="?/fokusErledigt"
      use:enhance={({ cancel }) => {
        const gemessen = gesamtMs(f, Date.now());
        if (gemessen > RUECKFRAGE_AB_MS && !confirm(`${uhrText(gemessen)} gemessen. Stimmt das? Abbrechen hakt nicht ab.`)) {
          cancel();
          return;
        }
        fokus.beenden();
        return async ({ update }) => update();
      }}
    >
      <input type="hidden" name="id" value={f.aufgabeId} />
      <input type="hidden" name="dauer_min" value={minutenFuerDauer(ms)} />
      <button
        type="submit"
        class="inline-flex items-center gap-1.5 rounded-full bg-accent-500 px-3 py-1.5 text-sm font-medium text-accent-ink"
        ><Icon name="check" size={14} /> Erledigt</button
      >
    </form>
    <button
      type="button"
      onclick={() => fokus.beenden()}
      class="text-muted hover:text-text"
      title="Fokus beenden, ohne abzuhaken; die Messung verfällt"
      aria-label="Fokus beenden"><Icon name="x" size={16} /></button
    >
  </div>
{/if}
