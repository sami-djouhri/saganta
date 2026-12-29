<script lang="ts">
  import { untrack } from 'svelte';
  import { enhance } from '$app/forms';
  import { Button, Icon } from '@saganta/ui';
  import { ortHinweis } from '#lib/anzeige.ts';
  import type { Jahrestag, Kontakt } from '#lib/typen.ts';
  import { ZUSATZ_MAX } from '#lib/sicht/krypto.ts';
  import {
    ADRESS_ARTEN,
    BEZIEHUNGEN_VORSCHLAG,
    MAIL_ARTEN,
    TELEFON_ARTEN,
    listenVon,
    type Beziehung,
    type Eintrag,
    type Verweis,
  } from '#lib/mehrfach.ts';

  interface Props {
    kontakt?: Kontakt | null;
    gruppen: string[];
    aktion: string;
    knopf: string;
    abfangen?: ((fd: FormData) => Promise<string | null>) | null;
    /** Andere Kontakte, auf die eine Beziehung zeigen kann. */
    andere?: { id: string; name: string }[];
  }
  let { kontakt = null, gruppen, aktion, knopf, abfangen = null, andere = [] }: Props = $props();
  let fehler = $state('');

  // Nur der Anfangsstand: die Seite baut das Formular nach dem Speichern neu ({#key}).
  let jahrestage = $state<Jahrestag[]>(untrack(() => kontakt?.jahrestage.map((j) => ({ ...j })) ?? []));
  let sendet = $state(false);
  const start = untrack(() => (kontakt ? listenVon(kontakt) : null));
  // Eine leere Zeile je Liste, damit ein neuer Kontakt gleich eine Nummer bekommt.
  let telefone = $state<Eintrag[]>(start?.telefone.length ? start.telefone.map((e) => ({ ...e })) : [{ art: 'mobil', wert: '' }]);
  let emails = $state<Eintrag[]>(start?.emails.length ? start.emails.map((e) => ({ ...e })) : [{ art: 'privat', wert: '' }]);
  let adressen = $state<Eintrag[]>(start?.adressen.length ? start.adressen.map((e) => ({ ...e })) : [{ art: 'wohnung', wert: '' }]);
  let links = $state<Verweis[]>(start?.links.map((e) => ({ ...e })) ?? []);
  let beziehungen = $state<Beziehung[]>(start?.beziehungen.map((e) => ({ ...e })) ?? []);
  const andereSortiert = $derived([...andere].filter((a) => a.id !== kontakt?.id).sort((a, b) => a.name.localeCompare(b.name)));
  const nameVon = (id: string | null) => andere.find((a) => a.id === id)?.name ?? '';

  const feldKlasse =
    'w-full rounded-md border border-border-stark bg-surface-2 px-3 py-2 text-sm outline-none focus:border-akzent';
</script>

<form
  method="POST"
  action={aktion}
  class="space-y-4"
  use:enhance={({ formData, cancel }) => {
    sendet = true;
    fehler = '';
    if (abfangen) {
      cancel();
      void abfangen(formData).then((f) => {
        fehler = f ?? '';
        sendet = false;
      });
      return;
    }
    return async ({ update }) => {
      await update({ reset: false });
      sendet = false;
    };
  }}
>
  <label class="block space-y-1">
    <span class="text-sm text-muted">Name</span>
    <input name="name" required maxlength="200" value={kontakt?.name ?? ''} class={feldKlasse} autocomplete="off" />
  </label>
  {#if abfangen}
    <!-- Nur verschlüsselt: der Zusatz steht allein im Chiffrat, der Dienst kennt das Feld nicht. -->
    <label class="block space-y-1" id="zusatz">
      <span class="text-sm text-muted">Zusatz (unterscheidet bei gleichem Namen, etwa „Arbeit“)</span>
      <input name="zusatz" maxlength={ZUSATZ_MAX} value={kontakt?.zusatz ?? ''} class={feldKlasse} autocomplete="off" />
    </label>
  {/if}

{#snippet entfernen(label: string, weg: () => void)}
    <button
      type="button"
      class="grid min-h-11 w-11 shrink-0 place-items-center rounded-md border border-border text-muted hover:text-text"
      aria-label={label}
      onclick={weg}><Icon name="x" size={14} /></button
    >
  {/snippet}
  {#snippet dazu(text: string, neu: () => void)}
    <button type="button" class="inline-flex items-center gap-1.5 text-sm text-muted hover:text-text" onclick={neu}>
      <Icon name="plus" size={14} /> {text}
    </button>
  {/snippet}

  <fieldset class="space-y-2">
    <legend class="text-sm text-muted">Telefon</legend>
    {#each telefone as t, i (i)}
      <div class="flex gap-2">
        <select name="tel_art" bind:value={t.art} aria-label="Art der Nummer" class="{feldKlasse} max-w-32">
          {#each Object.entries(TELEFON_ARTEN) as [wert, text] (wert)}<option value={wert}>{text}</option>{/each}
        </select>
        <input name="tel_wert" type="tel" maxlength="50" bind:value={t.wert} aria-label="Nummer" class={feldKlasse} />
        {@render entfernen('Nummer entfernen', () => (telefone = telefone.filter((_, k) => k !== i)))}
      </div>
    {/each}
    {#if telefone.length < 10}{@render dazu('Nummer', () => (telefone = [...telefone, { art: 'mobil', wert: '' }]))}{/if}
  </fieldset>

  <fieldset class="space-y-2">
    <legend class="text-sm text-muted">Mail</legend>
    {#each emails as m, i (i)}
      <div class="flex gap-2">
        <select name="mail_art" bind:value={m.art} aria-label="Art der Mail" class="{feldKlasse} max-w-32">
          {#each Object.entries(MAIL_ARTEN) as [wert, text] (wert)}<option value={wert}>{text}</option>{/each}
        </select>
        <input name="mail_wert" type="email" maxlength="300" bind:value={m.wert} aria-label="Mailadresse" class={feldKlasse} />
        {@render entfernen('Mail entfernen', () => (emails = emails.filter((_, k) => k !== i)))}
      </div>
    {/each}
    {#if emails.length < 10}{@render dazu('Mail', () => (emails = [...emails, { art: 'privat', wert: '' }]))}{/if}
  </fieldset>

  <fieldset class="space-y-2">
    <legend class="text-sm text-muted">Adressen</legend>
    {#each adressen as a, i (i)}
      <div class="flex gap-2">
        <select name="adr_art" bind:value={a.art} aria-label="Art der Adresse" class="{feldKlasse} max-w-32">
          {#each Object.entries(ADRESS_ARTEN) as [wert, text] (wert)}<option value={wert}>{text}</option>{/each}
        </select>
        <input name="adr_wert" maxlength="300" bind:value={a.wert} aria-label="Adresse" placeholder="Straße Nr, PLZ Ort" class={feldKlasse} />
        {@render entfernen('Adresse entfernen', () => (adressen = adressen.filter((_, k) => k !== i)))}
      </div>
    {/each}
    {#if adressen.length < 5}{@render dazu('Adresse', () => (adressen = [...adressen, { art: 'arbeit', wert: '' }]))}{/if}
    <span class="block text-xs text-muted">Die Wohnung (sonst die erste Adresse) steht auf der Karte.</span>
    {#if kontakt}
      {const ort = $derived(ortHinweis(kontakt))}
      {#if ort}
        <span class="block text-xs text-muted">
          {ort.text}{#if ort.karte} · <a href={ort.karte} class="text-akzent underline">Karte öffnen</a>{/if}
        </span>
      {/if}
    {/if}
  </fieldset>

  <div class="grid gap-4 sm:grid-cols-2">
    <label class="block space-y-1">
      <span class="text-sm text-muted">Geburtstag</span>
      <input name="geburtstag" type="date" value={kontakt?.geburtstag ?? ''} class={feldKlasse} />
    </label>
    <label class="block space-y-1">
      <span class="text-sm text-muted">Gruppe</span>
      <input name="gruppe" maxlength="60" list="gruppen-liste" value={kontakt?.gruppe ?? ''} class={feldKlasse} placeholder="z. B. Familie" />
      <datalist id="gruppen-liste">
        {#each gruppen as g (g)}<option value={g}></option>{/each}
      </datalist>
    </label>
  </div>

  <fieldset class="space-y-2">
    <legend class="text-sm text-muted">Jahrestage</legend>
    {#each jahrestage as j, i (i)}
      <div class="flex gap-2">
        <input name="jt_bezeichnung" bind:value={j.bezeichnung} maxlength="80" placeholder="z. B. Hochzeitstag" aria-label="Bezeichnung" class={feldKlasse} />
        <input name="jt_datum" type="date" bind:value={j.datum} aria-label="Datum" class="{feldKlasse} max-w-44" />
        <button
          type="button"
          class="grid min-h-11 w-11 shrink-0 place-items-center rounded-md border border-border text-muted hover:text-text"
          aria-label="Jahrestag entfernen"
          onclick={() => (jahrestage = jahrestage.filter((_, k) => k !== i))}><Icon name="x" size={14} /></button
        >
      </div>
    {/each}
    <button
      type="button"
      class="inline-flex items-center gap-1.5 text-sm text-muted hover:text-text"
      onclick={() => (jahrestage = [...jahrestage, { bezeichnung: '', datum: '' }])}
    >
      <Icon name="plus" size={14} /> Jahrestag
    </button>
    <p class="text-xs text-muted">
      {#if abfangen}
        Im Kalender stehen sie als „Geburtstag (privat)“, ohne Namen. Erinnern tut die Kontakte-App am Handy.
      {:else}
        Geburtstage und Jahrestage stehen im Kalender. Erinnerung kommt am Tag und drei Tage vorher.
      {/if}
    </p>
  </fieldset>

  <fieldset class="space-y-2">
    <legend class="text-sm text-muted">Beziehungen</legend>
    {#each beziehungen as b, i (i)}
      <div class="flex flex-wrap gap-2 sm:flex-nowrap">
        <input name="bez_art" bind:value={b.art} maxlength="60" list="beziehung-vorschlag" placeholder="z. B. Schwester" aria-label="Beziehung" class="{feldKlasse} sm:max-w-40" />
        <select
          name="bez_kontakt"
          bind:value={b.kontakt_id}
          aria-label="Kontakt"
          class="{feldKlasse} sm:max-w-56"
          onchange={() => { if (b.kontakt_id) b.name = nameVon(b.kontakt_id); }}
        >
          <option value={null}>(nur Name)</option>
          {#each andereSortiert as a (a.id)}<option value={a.id}>{a.name}</option>{/each}
        </select>
        {#if b.kontakt_id}
          <input type="hidden" name="bez_name" value={nameVon(b.kontakt_id) || b.name} />
        {:else}
          <input name="bez_name" bind:value={b.name} maxlength="200" placeholder="Name" aria-label="Name" class={feldKlasse} />
        {/if}
        {@render entfernen('Beziehung entfernen', () => (beziehungen = beziehungen.filter((_, k) => k !== i)))}
      </div>
    {/each}
    <datalist id="beziehung-vorschlag">
      {#each BEZIEHUNGEN_VORSCHLAG as v (v)}<option value={v}></option>{/each}
    </datalist>
    {#if beziehungen.length < 30}{@render dazu('Beziehung', () => (beziehungen = [...beziehungen, { art: '', kontakt_id: null, name: '' }]))}{/if}
  </fieldset>

  <fieldset class="space-y-2">
    <legend class="text-sm text-muted">Webseiten</legend>
    {#each links as l, i (i)}
      <div class="flex gap-2">
        <input name="link_bez" bind:value={l.bezeichnung} maxlength="80" placeholder="z. B. Blog" aria-label="Bezeichnung" class="{feldKlasse} max-w-36" />
        <input name="link_url" type="url" bind:value={l.url} maxlength="500" placeholder="https://…" aria-label="Adresse der Webseite" class={feldKlasse} />
        {@render entfernen('Webseite entfernen', () => (links = links.filter((_, k) => k !== i)))}
      </div>
    {/each}
    {#if links.length < 10}{@render dazu('Webseite', () => (links = [...links, { bezeichnung: '', url: '' }]))}{/if}
  </fieldset>

  <label class="block space-y-1">
    <span class="text-sm text-muted">Notiz</span>
    <textarea name="notiz" rows="3" maxlength="10000" class={feldKlasse}>{kontakt?.notiz ?? ''}</textarea>
  </label>

  {#if fehler}<p class="text-sm text-fehler" role="alert">{fehler}</p>{/if}
  <Button type="submit" disabled={sendet}>{sendet ? 'Speichert…' : knopf}</Button>
</form>
