<script lang="ts">
  import { Icon } from '@saganta/ui';
  import { gruppenStil, kuerzel } from '#lib/anzeige.ts';
  import { bildEntfernen, bildHolen, bildSetzen, verkleinern } from '#lib/bild.ts';
  import { tresor } from '#lib/sicht/tresor.svelte.ts';

  interface Props {
    id: string;
    name: string;
    gruppe: string | null;
    gesperrt: boolean;
    privat: boolean;
    bildStand: string | null;
    /** Nach einer Änderung (neuer Stand oder `null`). */
    geaendert?: () => void;
  }
  let { id, name, gruppe, gesperrt, privat, bildStand, geaendert }: Props = $props();

  let url = $state<string | null>(null);
  let fehler = $state('');
  let arbeitet = $state(false);
  let wahl: HTMLInputElement | undefined = $state();

  $effect(() => {
    const stand = bildStand;
    const schluessel = privat ? tresor.aktiv : null;
    url = null;
    if (!stand || (privat && !schluessel)) return;
    let aktuell = true;
    void bildHolen(id, stand, schluessel).then((u) => {
      if (aktuell) url = u;
    }, () => undefined);
    return () => {
      aktuell = false;
    };
  });

  async function gewaehlt(e: Event) {
    const datei = (e.currentTarget as HTMLInputElement).files?.[0];
    if (!datei) return;
    fehler = '';
    arbeitet = true;
    try {
      if (privat && !tresor.aktiv) throw new Error('Erst oben entsperren.');
      await bildSetzen(id, await verkleinern(datei), privat ? tresor.aktiv : null);
      geaendert?.();
    } catch (err) {
      fehler = err instanceof Error && err.message ? err.message.slice(0, 200) : 'Das Bild ließ sich nicht speichern.';
    } finally {
      arbeitet = false;
      if (wahl) wahl.value = '';
    }
  }

  async function entfernen() {
    fehler = '';
    arbeitet = true;
    try {
      await bildEntfernen(id);
      geaendert?.();
    } catch {
      fehler = 'Das Bild ließ sich nicht entfernen.';
    } finally {
      arbeitet = false;
    }
  }
</script>

<div class="flex shrink-0 flex-col items-center gap-1">
  {#if url}
    <img src={url} alt="Profilbild von {name}" class="h-20 w-20 rounded-full border border-border object-cover" />
  {:else}
    <span
      class="flex h-20 w-20 items-center justify-center rounded-full border text-xl font-semibold"
      style={gruppe ? gruppenStil(gruppe) : ''}
      aria-hidden="true">{#if gesperrt}<Icon name="lock" size={20} />{:else}{kuerzel(name)}{/if}</span
    >
  {/if}
  {#if !gesperrt}
    <div class="flex gap-2 text-xs">
      <label class="inline-flex min-h-11 cursor-pointer items-center px-2 text-muted hover:text-text focus-within:text-text focus-within:underline">
        {arbeitet ? '…' : bildStand ? 'Ändern' : 'Bild'}
        <input bind:this={wahl} type="file" accept="image/*" class="sr-only" disabled={arbeitet} onchange={gewaehlt} />
      </label>
      {#if bildStand}
        <button type="button" class="inline-flex min-h-11 items-center px-2 text-muted hover:text-fehler" disabled={arbeitet} onclick={entfernen}>Entfernen</button>
      {/if}
    </div>
  {/if}
  {#if fehler}<p class="max-w-40 text-center text-xs text-fehler" role="alert">{fehler}</p>{/if}
</div>
