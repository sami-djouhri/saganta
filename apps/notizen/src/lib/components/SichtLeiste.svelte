<script lang="ts">
  import { onMount } from 'svelte';
  import { invalidateAll } from '$app/navigation';
  import { Button, Icon } from '@saganta/ui';
  import { MINDESTLAENGE_PASSPHRASE, SichtFehler } from '#lib/sicht/krypto.ts';
  import { tresor } from '#lib/sicht/tresor.svelte.ts';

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

  let wechselOffen = $state(false);
  let altGeheimnis = $state('');
  let altNotfall = $state(false);
  let neu = $state('');
  let neuWiederholung = $state('');
  let wechselFehler = $state('');
  let neuZuKurz = $derived(neu.length > 0 && neu.length < MINDESTLAENGE_PASSPHRASE);
  let neuUngleich = $derived(neuWiederholung.length > 0 && neu !== neuWiederholung);
  let wechselBereit = $derived(
    !!altGeheimnis && neu.length >= MINDESTLAENGE_PASSPHRASE && neu === neuWiederholung,
  );

  function wechselSchliessen() {
    wechselOffen = false;
    altGeheimnis = neu = neuWiederholung = wechselFehler = '';
    altNotfall = false;
  }

  async function wechseln(e: SubmitEvent) {
    e.preventDefault();
    if (!wechselBereit) return;
    laeuft = true;
    wechselFehler = '';
    try {
      await tresor.passphraseWechseln(altGeheimnis, altNotfall, neu);
      wechselSchliessen();
      hinweis = 'Neue Passphrase gilt ab jetzt für Notizen und Kontakte. Der Notfallzettel bleibt gültig.';
    } catch (err) {
      wechselFehler = err instanceof Error ? err.message : 'Wechsel fehlgeschlagen. Die Passphrase ist unverändert.';
    } finally {
      laeuft = false;
    }
  }

  let anlegenOffen = $state(false);
  let anlegenPass = $state('');
  let anlegenWiederholung = $state('');
  let anlegenFehler = $state('');
  let notfallzettel = $state('');
  let notiert = $state(false);
  let anlegenZuKurz = $derived(anlegenPass.length > 0 && anlegenPass.length < MINDESTLAENGE_PASSPHRASE);
  let anlegenUngleich = $derived(anlegenWiederholung.length > 0 && anlegenPass !== anlegenWiederholung);
  let anlegenBereit = $derived(anlegenPass.length >= MINDESTLAENGE_PASSPHRASE && anlegenPass === anlegenWiederholung);

  function anlegenSchliessen() {
    anlegenOffen = notiert = false;
    anlegenPass = anlegenWiederholung = anlegenFehler = notfallzettel = '';
  }

  async function anlegen(e: SubmitEvent) {
    e.preventDefault();
    if (!anlegenBereit || laeuft) return;
    laeuft = true;
    anlegenFehler = '';
    try {
      notfallzettel = await tresor.wurzelAnlegen(anlegenPass);
      anlegenPass = anlegenWiederholung = '';
    } catch (err) {
      anlegenFehler = err instanceof Error ? err.message : 'Anlegen fehlgeschlagen. Es wurde nichts angelegt.';
    } finally {
      laeuft = false;
    }
  }

  async function zettelKopieren() {
    try {
      await navigator.clipboard.writeText(notfallzettel);
    } catch {
      /* Ohne Zwischenablage bleibt Abschreiben, und das ist der vorgesehene Weg. */
    }
  }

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
    <span class="flex items-center gap-2">
      {#if tresor.zustand === 'gesperrt'}
        <button type="button" class="rounded px-1.5 py-0.5 text-xs text-muted hover:bg-surface-2 hover:text-text max-md:min-h-11" onclick={() => (wechselOffen = true)}>Passphrase ändern</button>
      {/if}
      <Button type="button" size="sm" onclick={() => (dialogOffen = true)}>
        {tresor.zustand === 'gesperrt' ? 'Entsperren' : 'Einrichten'}
      </Button>
    </span>
  </div>
{:else if tresor.zustand === 'offen'}
  <div class="flex items-center justify-end gap-2 font-mono text-[0.75rem] text-muted">
    <Icon name="key" size={12} /> entsperrt
    <button type="button" class="rounded px-1.5 py-0.5 hover:bg-surface-2 hover:text-text max-md:min-h-11" onclick={() => (wechselOffen = true)}>Passphrase ändern</button>
    <button type="button" class="rounded px-1.5 py-0.5 hover:bg-surface-2 hover:text-text max-md:min-h-11" onclick={() => tresor.sperren()}>sperren</button>
  </div>
{:else if tresor.zustand === 'tagebuch-fehlt'}
  <div class="konsole-feld flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm">
    <span class="flex items-center gap-2">
      <Icon name="lock" size={16} />
      Für private Notizen und Kontakte braucht es zuerst einen Tresor (eine Passphrase für beides).
    </span>
    <Button type="button" size="sm" onclick={() => (anlegenOffen = true)}>Tresor anlegen</Button>
  </div>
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
          Mit der Passphrase deines Tresors. Danach sind alle Notizen außerhalb gemeinsamer Bücher nur
          noch in deinen Geräten lesbar, auch frühere Stände und der Papierkorb. Das Buch „Homelab“ entsteht
          als gemeinsames Buch, dort bleibt Klartext möglich. Zurück geht es nicht über den Server, nur
          Notiz für Notiz.
        </p>
      {:else}
        <p class="mt-2 text-sm text-muted">Dieselbe Passphrase wie in Kontakte. Sie verlässt diesen Browser nicht.</p>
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

{#if wechselOffen}
  <div class="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4" role="presentation" onclick={(e) => e.target === e.currentTarget && !laeuft && wechselSchliessen()}>
    <form class="konsole-feld w-full max-w-md bg-surface p-5" onsubmit={wechseln} aria-labelledby="wechsel-titel">
      <h2 id="wechsel-titel" class="font-display text-xl">Passphrase ändern</h2>
      <p class="mt-2 text-sm text-muted">
        Gilt für Notizen und Kontakte zugleich. Neu verpackt wird hier im Browser, keine der beiden Passphrasen
        verlässt ihn. Der Notfallzettel bleibt gültig.
      </p>
      <label class="mt-4 block text-sm">
        <span class="text-muted">{altNotfall ? 'Notfallzettel (Wiederherstellungsschlüssel)' : 'Bisherige Passphrase'}</span>
        <!-- svelte-ignore a11y_autofocus -->
        <input
          type={altNotfall ? 'text' : 'password'}
          bind:value={altGeheimnis}
          autocomplete={altNotfall ? 'off' : 'current-password'}
          autofocus
          class="mt-1 w-full rounded-md border border-border-stark bg-surface px-3 py-2 font-mono text-base max-md:min-h-11"
        />
      </label>
      <label class="mt-2 flex items-center gap-2 text-xs text-muted">
        <input type="checkbox" bind:checked={altNotfall} /> Passphrase vergessen: Notfallzettel nehmen
      </label>
      <label class="mt-4 block text-sm">
        <span class="text-muted">Neue Passphrase (mindestens {MINDESTLAENGE_PASSPHRASE} Zeichen)</span>
        <input type="password" bind:value={neu} autocomplete="new-password"
          class="mt-1 w-full rounded-md border border-border-stark bg-surface px-3 py-2 font-mono text-base max-md:min-h-11" />
      </label>
      <label class="mt-2 block text-sm">
        <span class="text-muted">Neue Passphrase wiederholen</span>
        <input type="password" bind:value={neuWiederholung} autocomplete="new-password"
          class="mt-1 w-full rounded-md border border-border-stark bg-surface px-3 py-2 font-mono text-base max-md:min-h-11" />
      </label>
      {#if neuZuKurz}<p class="mt-2 text-xs text-warnung">Noch zu kurz.</p>{/if}
      {#if neuUngleich}<p class="mt-2 text-xs text-warnung">Die beiden neuen Eingaben sind verschieden.</p>{/if}
      {#if wechselFehler}<p class="mt-3 text-sm text-fehler" role="alert">{wechselFehler}</p>{/if}
      <div class="mt-4 flex justify-end gap-2">
        <Button type="button" variant="ghost" size="sm" disabled={laeuft} onclick={wechselSchliessen}>Abbrechen</Button>
        <Button type="submit" size="sm" disabled={laeuft || !wechselBereit}>{laeuft ? 'Verpacke…' : 'Ändern'}</Button>
      </div>
    </form>
  </div>
{/if}

{#if anlegenOffen}
  <div class="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4" role="presentation" onclick={(e) => e.target === e.currentTarget && !laeuft && !notfallzettel && anlegenSchliessen()}>
    {#if notfallzettel}
      <div class="konsole-feld w-full max-w-md bg-surface p-5" role="dialog" aria-modal="true" aria-labelledby="zettel-titel">
        <h2 id="zettel-titel" class="font-display text-xl">Der Notfallzettel</h2>
        <p class="mt-2 text-sm text-muted">
          Der einzige Weg zurück, wenn die Passphrase verloren geht. Er erscheint jetzt einmal und danach nie
          wieder, auch nicht vom Server: der kennt ihn nicht.
        </p>
        <p class="mt-4 select-all rounded-md border border-border bg-surface-2 px-4 py-4 text-center font-mono text-base tracking-widest">
          {notfallzettel}
        </p>
        <div class="mt-2 flex gap-2">
          <Button type="button" variant="ghost" size="sm" onclick={zettelKopieren}><Icon name="copy" size={16} /> Kopieren</Button>
          <Button type="button" variant="ghost" size="sm" onclick={() => window.print()}><Icon name="printer" size={16} /> Drucken</Button>
        </div>
        <p class="mt-4 text-sm text-muted">
          Gut aufgehoben ist er im Passwortspeicher oder ausgedruckt an einem Ort, den man auch ohne Rechner findet.
          Wer Passphrase und Zettel verliert, verliert die privaten Notizen und Kontakte endgültig, auch aus jeder Sicherung.
        </p>
        <label class="mt-4 flex items-start gap-2 text-sm">
          <input type="checkbox" bind:checked={notiert} class="mt-1" />
          <span>Ich habe den Zettel notiert oder gespeichert.</span>
        </label>
        <div class="mt-4 flex justify-end">
          <Button type="button" size="sm" disabled={!notiert} onclick={anlegenSchliessen}>Weiter</Button>
        </div>
      </div>
    {:else}
      <form class="konsole-feld w-full max-w-md bg-surface p-5" onsubmit={anlegen} aria-labelledby="anlegen-titel">
        <h2 id="anlegen-titel" class="font-display text-xl">Tresor anlegen</h2>
        <p class="mt-2 text-sm text-muted">
          Eine Passphrase für Notizen und Kontakte. Der Schlüssel entsteht hier im Browser, der Server verwahrt ihn
          nur verschlossen. Danach kommt der Notfallzettel, und erst im nächsten Schritt werden Notizen privat.
        </p>
        <label class="mt-4 block text-sm">
          <span class="text-muted">Passphrase (mindestens {MINDESTLAENGE_PASSPHRASE} Zeichen)</span>
          <!-- svelte-ignore a11y_autofocus -->
          <input type="password" bind:value={anlegenPass} autocomplete="new-password" autofocus
            class="mt-1 w-full rounded-md border border-border-stark bg-surface px-3 py-2 font-mono text-base max-md:min-h-11" />
        </label>
        <label class="mt-2 block text-sm">
          <span class="text-muted">Noch einmal</span>
          <input type="password" bind:value={anlegenWiederholung} autocomplete="new-password"
            class="mt-1 w-full rounded-md border border-border-stark bg-surface px-3 py-2 font-mono text-base max-md:min-h-11" />
        </label>
        <p class="mt-2 text-xs text-muted">Ein Satz, den nur du kennst, ist besser als ein kurzes Kunstwort.</p>
        {#if anlegenZuKurz}<p class="mt-2 text-xs text-warnung">Noch zu kurz.</p>{/if}
        {#if anlegenUngleich}<p class="mt-2 text-xs text-warnung">Die beiden Eingaben sind verschieden.</p>{/if}
        {#if anlegenFehler}<p class="mt-3 text-sm text-fehler" role="alert">{anlegenFehler}</p>{/if}
        <div class="mt-4 flex justify-end gap-2">
          <Button type="button" variant="ghost" size="sm" disabled={laeuft} onclick={anlegenSchliessen}>Abbrechen</Button>
          <Button type="submit" size="sm" disabled={laeuft || !anlegenBereit}>{laeuft ? 'Lege an…' : 'Anlegen'}</Button>
        </div>
      </form>
    {/if}
  </div>
{/if}
