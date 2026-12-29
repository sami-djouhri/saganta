<script lang="ts">
  import { ENERGIE, istLeer, zeilen, type Rueckblick } from '#lib/rueckblick.ts';

  interface Props {
    tag: string;
  }
  let { tag }: Props = $props();

  let rueckblick = $state<Rueckblick | null>(null);
  let stand = $state<'laedt' | 'da' | 'fehler'>('laedt');
  let offen = $state(false);
  let speichert = $state(false);
  let fehler = $state<string | null>(null);
  let form = $state({ what_went_well: '', blockers: '', carry_over_to_tomorrow: '', energy_level: '' });

  $effect(() => {
    const fuer = tag;
    stand = 'laedt';
    offen = false;
    fehler = null;
    fetch(`/rueckblick?tag=${fuer}`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((r: Rueckblick | null) => {
        if (fuer !== tag) return;
        rueckblick = r;
        stand = 'da';
      })
      .catch(() => {
        if (fuer === tag) stand = 'fehler';
      });
  });

  function oeffnen() {
    form = {
      what_went_well: rueckblick?.what_went_well ?? '',
      blockers: rueckblick?.blockers ?? '',
      carry_over_to_tomorrow: rueckblick?.carry_over_to_tomorrow ?? '',
      energy_level: rueckblick?.energy_level ?? '',
    };
    fehler = null;
    offen = true;
  }

  async function speichern(e: SubmitEvent) {
    e.preventDefault();
    speichert = true;
    fehler = null;
    try {
      const r = await fetch(`/rueckblick?tag=${tag}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      });
      if (!r.ok) throw new Error(String(r.status));
      rueckblick = await r.json();
      offen = false;
    } catch {
      fehler = 'Speichern gerade nicht möglich.';
    } finally {
      speichert = false;
    }
  }

  const leer = $derived(istLeer(rueckblick));
  const knopf = 'rounded-lg border border-border-stark px-3 py-1 text-xs hover:bg-surface-2';
  const feld = 'w-full rounded-lg border border-border-stark bg-surface px-2.5 py-1.5 text-sm text-text';
</script>

<div class="mt-4 space-y-2 border-t border-border pt-3">
  <div class="flex items-center justify-between gap-2">
    <h3 class="font-mono text-xs uppercase tracking-wider text-muted">Rückblick</h3>
    {#if stand === 'da' && !offen}
      <button type="button" class={knopf} onclick={oeffnen}>{leer ? 'Eintragen' : 'Bearbeiten'}</button>
    {/if}
  </div>
  {#if stand === 'laedt'}
    <p class="text-xs text-muted">Lädt …</p>
  {:else if stand === 'fehler'}
    <p class="text-xs text-muted">Rückblick gerade nicht erreichbar.</p>
  {:else if offen}
    <form class="space-y-2" onsubmit={speichern}>
      <label class="block space-y-1 text-xs text-muted"
        >Was lief gut?<textarea rows="2" maxlength="4000" bind:value={form.what_went_well} class={feld}></textarea></label
      >
      <label class="block space-y-1 text-xs text-muted"
        >Was hat gebremst?<textarea rows="2" maxlength="4000" bind:value={form.blockers} class={feld}></textarea></label
      >
      <label class="block space-y-1 text-xs text-muted"
        >Mit nach morgen<textarea rows="2" maxlength="4000" bind:value={form.carry_over_to_tomorrow} class={feld}
        ></textarea></label
      >
      <fieldset class="space-y-1">
        <legend class="text-xs text-muted">Energie</legend>
        <div class="flex flex-wrap gap-1.5">
          {#each ENERGIE as [wert, name] (wert)}
            <button
              type="button"
              aria-pressed={form.energy_level === wert}
              onclick={() => (form.energy_level = form.energy_level === wert ? '' : wert)}
              class="{knopf} {form.energy_level === wert ? 'border-accent-500 bg-accent-500/15 text-akzent' : ''}"
              >{name}</button
            >
          {/each}
        </div>
      </fieldset>
      {#if fehler}<p class="text-xs text-kupfer">{fehler}</p>{/if}
      <div class="flex gap-2">
        <button
          type="submit"
          disabled={speichert}
          class="rounded-lg bg-accent-500 px-3 py-1 text-xs font-medium text-accent-ink hover:bg-accent-400 disabled:opacity-50"
          >Speichern</button
        >
        <button type="button" class={knopf} onclick={() => (offen = false)}>Abbrechen</button>
      </div>
    </form>
  {:else if leer}
    <p class="text-xs text-muted">Noch nichts eingetragen.</p>
  {:else}
    <dl class="space-y-0.5 text-sm">
      {#each zeilen(rueckblick) as [name, wert] (name)}
        <div class="flex gap-1.5">
          <dt class="shrink-0 font-medium">{name}:</dt>
          <dd class="min-w-0 break-words text-muted">{wert}</dd>
        </div>
      {/each}
    </dl>
  {/if}
</div>
