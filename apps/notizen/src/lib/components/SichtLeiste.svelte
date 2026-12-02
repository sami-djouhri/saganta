<script lang="ts">
  import { onMount } from 'svelte';
  import { invalidateAll } from '$app/navigation';
  import { Button, Icon } from '@saganta/ui';
  import { SichtFehler } from '$lib/sicht/krypto';
  import { tresor } from '$lib/sicht/tresor.svelte';

  let { host }: { host: string } = $props();

  let dialogOffen = $state(false);
  let geheimnis = $state('');
  let notfall = $state(false);
  let laeuft = $state(false);
  let fehler = $state('');
  let hinweis = $state('');

  onMount(() => {
    void tresor.starten();
    return () => tresor.beenden();
  });

  let tagebuchAdresse = $derived(`https://tagebuch.${host.split('.').slice(-2).join('.')}`);

  async function absenden(e: SubmitEvent) {
    e.preventDefault();
    if (!geheimnis) return;
    laeuft = true;
    fehler = '';
    try {
      const r = await tresor.entsperren(geheimnis, notfall);
      geheimnis = '';
      dialogOffen = false;
      if (r.versiegelt !== undefined) {
        hinweis =
          r.versiegelt === 1
            ? 'Eingerichtet. Eine Notiz ist jetzt nur noch hier im Gerät lesbar, das Buch „Homelab“ ist gemeinsam.'
            : `Eingerichtet. ${r.versiegelt} Notizen sind jetzt nur noch hier im Gerät lesbar, das Buch „Homelab“ ist gemeinsam.`;
      }
      await invalidateAll();
    } catch (err) {
      fehler = err instanceof SichtFehler || err instanceof Error ? err.message : 'Entsperren fehlgeschlagen.';
    } finally {
      laeuft = false;
    }
  }
</script>

{#if tresor.zustand === 'gesperrt' || tresor.zustand === 'ohne-tresor'}
  <div class="konsole-feld flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm">
    <span class="flex items-center gap-2">
      <Icon name="lock" size={16} />
      {#if tresor.zustand === 'gesperrt'}
        Private Notizen sind gesperrt.
      {:else}
        Notizen privat machen: danach liest sie nur noch dein Gerät, nicht der Server.
      {/if}
    </span>
    <Button type="button" size="sm" onclick={() => (dialogOffen = true)}>
      {tresor.zustand === 'gesperrt' ? 'Entsperren' : 'Einrichten'}
    </Button>
  </div>
{:else if tresor.zustand === 'offen'}
  <div class="flex items-center justify-end gap-2 font-mono text-[0.68rem] text-muted">
    <Icon name="key" size={12} /> entsperrt
    <button type="button" class="rounded px-1.5 py-0.5 hover:bg-surface-2 hover:text-text max-md:min-h-11" onclick={() => tresor.sperren()}>sperren</button>
  </div>
{:else if tresor.zustand === 'tagebuch-fehlt'}
  <p class="konsole-feld px-4 py-3 text-sm">
    Für private Notizen braucht es den Tresor im Tagebuch (eine Passphrase für beides).
    <a class="text-akzent underline" href={tagebuchAdresse}>Im Tagebuch einrichten</a>, dann hier entsperren.
  </p>
{:else if tresor.zustand === 'nicht-erreichbar'}
  <p class="rounded-md border border-warnung/50 px-4 py-2 text-sm text-muted">
    Der Schlüsseldienst antwortet gerade nicht. Offene Notizen gehen, private bleiben gesperrt.
  </p>
{:else if tresor.zustand === 'kein-sicherer-kontext'}
  <p class="rounded-md border border-warnung/50 px-4 py-2 text-sm text-muted">
    Private Notizen gehen nur über https://notizen.home.arpa, nicht über eine IP-Adresse.
  </p>
{/if}

{#if hinweis}
  <p class="rounded-md border border-erfolg/40 bg-erfolg/5 px-4 py-2 text-sm" role="status">{hinweis}</p>
{/if}

{#if dialogOffen}
  <div class="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4" role="presentation" onclick={(e) => e.target === e.currentTarget && !laeuft && (dialogOffen = false)}>
    <form class="konsole-feld w-full max-w-md bg-surface p-5" onsubmit={absenden} aria-labelledby="sicht-titel">
      <h2 id="sicht-titel" class="font-display text-xl">
        {tresor.eingerichtet ? 'Private Notizen entsperren' : 'Notizen privat machen'}
      </h2>
      {#if !tresor.eingerichtet}
        <p class="mt-2 text-sm text-muted">
          Mit der Passphrase deines Tagebuchs. Danach sind alle Notizen außerhalb gemeinsamer Bücher nur
          noch in deinen Geräten lesbar, auch frühere Stände und der Papierkorb. Das Buch „Homelab“ entsteht
          als gemeinsames Buch, dort bleibt Klartext möglich. Zurück geht es nicht über den Server, nur
          Notiz für Notiz.
        </p>
      {:else}
        <p class="mt-2 text-sm text-muted">Dieselbe Passphrase wie im Tagebuch. Sie verlässt diesen Browser nicht.</p>
      {/if}
      <label class="mt-4 block text-sm">
        <span class="text-muted">{notfall ? 'Notfallzettel (Wiederherstellungsschlüssel)' : 'Passphrase'}</span>
        <!-- svelte-ignore a11y_autofocus -->
        <input
          type={notfall ? 'text' : 'password'}
          bind:value={geheimnis}
          autocomplete={notfall ? 'off' : 'current-password'}
          autofocus
          class="mt-1 w-full rounded-md border border-border-stark bg-surface px-3 py-2 font-mono text-base max-md:min-h-11"
        />
      </label>
      <label class="mt-2 flex items-center gap-2 text-xs text-muted">
        <input type="checkbox" bind:checked={notfall} /> Passphrase vergessen: Notfallzettel nehmen
      </label>
      {#if fehler}<p class="mt-3 text-sm text-fehler" role="alert">{fehler}</p>{/if}
      <div class="mt-4 flex justify-end gap-2">
        <Button type="button" variant="ghost" size="sm" disabled={laeuft} onclick={() => (dialogOffen = false)}>Abbrechen</Button>
        <Button type="submit" size="sm" disabled={laeuft || !geheimnis}>
          {laeuft ? 'Öffne…' : tresor.eingerichtet ? 'Entsperren' : 'Einrichten und verschlüsseln'}
        </Button>
      </div>
    </form>
  </div>
{/if}
