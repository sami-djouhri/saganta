<script lang="ts">
  import { FehlerZustand, Icon, LeerZustand, appUrlById, inhaltsfarbe } from '@saganta/ui';
  import { page } from '$app/state';
  import AufgabeZeile from '#lib/components/AufgabeZeile.svelte';
  import AufgabeDialog from '#lib/components/AufgabeDialog.svelte';
  import type { Aufgabe } from '#lib/aufgaben-bff.ts';
  import { browser } from '$app/env';
  import { PRIORITAETEN, PRIO_STIL, istOffen } from '#lib/ordnen.ts';
  import { BEREICH_PROJEKTE, SORTIERUNG_KOPF, SORTIERUNG_NAME, bereichsLeiste, imBereich, sortiert, sortierungAus, type Sortierung } from '#lib/ueberblick.ts';
  import { filterSlugs, passtZuProjekten } from '#lib/projektfilter.ts';
  import ProjektOptionen from '#lib/components/ProjektOptionen.svelte';
  import { nachWiedervorlage, warteEtikett, wartend } from '#lib/warten.ts';
  import type { ActionData, PageData } from './$types';

  let { data, form }: { data: PageData; form: ActionData } = $props();

  const heute = $derived(data.heute);
  const projekteNach = $derived(new Map(data.projekte.map((p) => [p.id, p])));
  const listenNach = $derived(new Map(data.listen.map((l) => [l.id, l])));
  const notizenBasis = $derived(appUrlById('notizen', page.url.host));

  // Die Filter leben im Browser, nicht in der Adresse: sie sind eine Sicht auf
  // dieselbe Liste, kein eigener Ort. Ein Neuladen setzt sie bewusst zurueck.
  // Ausnahme ist der Einstieg mit `?projekt=` (aus der Projektakte): er setzt
  // nur den Anfangswert.
  let bereich = $state<string | null>(null);
  let suche = $state('');
  let prio = $state<string>('');
  // svelte-ignore state_referenced_locally
  let projekt = $state<string>(data.startProjekt);
  // Ein Oberprojekt zeigt seine Unterprojekte mit (Entscheid U7); der
  // Schalter engt auf das Projekt selbst ein.
  let nurDieses = $state(false);
  let filterOffen = $state(false);
  const SORTIERUNG_SCHLUESSEL = 'aufgaben.alle.sortierung';
  let sortierung = $state<Sortierung>(sortierungAus(browser ? localStorage.getItem(SORTIERUNG_SCHLUESSEL) : null));
  $effect(() => {
    localStorage.setItem(SORTIERUNG_SCHLUESSEL, sortierung);
  });

  const projektSlug = $derived(projekt);
  const hatUnterprojekte = $derived(!!projektSlug && (data.teilbaum[projektSlug]?.length ?? 0) > 1);
  const projektSlugs = $derived(projektSlug ? filterSlugs(projektSlug, nurDieses, data.teilbaum) : null);

  const leiste = $derived(bereichsLeiste(data.aufgaben, data.listen));
  const offen = $derived(data.aufgaben.filter((a) => istOffen(a) && imBereich(a, bereich)));
  const gefiltert = $derived(!!prio || !!projekt);
  const suchend = $derived(!!suche.trim() || gefiltert);
  const treffer = $derived(
    offen
      .filter((a) => !prio || a.priority === prio)
      .filter((a) => !projektSlugs || passtZuProjekten(a, projektSlugs))
      .filter((a) => {
        const s = suche.trim().toLowerCase();
        return !s || a.title.toLowerCase().includes(s) || (a.description ?? '').toLowerCase().includes(s);
      }),
  );
  // Einmal je Stand gerechnet, nicht je Zeile.
  const wartendeIds = $derived(wartend(data.aufgaben, heute));
  const titelNach = $derived(new Map(data.aufgaben.map((a) => [a.id, a.title])));
  const gezeigt = $derived(sortiert(treffer.filter((a) => !wartendeIds.has(a.id)), heute, sortierung));
  const warten = $derived(nachWiedervorlage(treffer.filter((a) => wartendeIds.has(a.id))));
  let warteOffen = $state(false);
  const warteAuf = $derived(warteOffen || suchend);
  const etikett = (a: Aufgabe) => (wartendeIds.has(a.id) ? warteEtikett(a, (id) => titelNach.get(id)) : null);

  let gewaehlt = $state<Aufgabe | null>(null);
  const bearbeitet = $derived(gewaehlt ? (data.aufgaben.find((a) => a.id === gewaehlt!.id) ?? gewaehlt) : null);
  const notizenZu = $derived(bearbeitet ? (data.notizenNach[bearbeitet.id] ?? []) : []);
  const fehlermeldung = $derived(form && typeof form === 'object' && 'fehler' in form ? String(form.fehler) : null);
  const zeile = (a: Aufgabe) => ({
    projekt: a.project_id ? (projekteNach.get(a.project_id) ?? null) : null,
    liste: a.liste_id ? (listenNach.get(a.liste_id) ?? null) : null,
    notizen: data.notizenNach[a.id] ?? [],
  });
</script>

<svelte:head><title>Alle · Saganta Aufgaben</title></svelte:head>

<div class="space-y-4">
  <!-- Bereiche als Chips, waagerecht wischbar -->
  <div class="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1" role="toolbar" aria-label="Bereich wählen">
    <button
      type="button"
      onclick={() => (bereich = null)}
      aria-pressed={bereich === null}
      class="shrink-0 rounded-full px-4 py-1.5 text-sm {bereich === null ? 'bg-accent-500 font-semibold text-accent-ink' : 'border border-border bg-surface-2/60 text-muted hover:text-text'}"
      >Alle</button
    >
    {#each leiste as e (e.schluessel)}
      <button
        type="button"
        onclick={() => (bereich = bereich === e.schluessel ? null : e.schluessel)}
        aria-pressed={bereich === e.schluessel}
        aria-label="{e.name}, {e.offen} offen"
        class="inline-flex shrink-0 items-center gap-1.5 rounded-full px-4 py-1.5 text-sm {bereich === e.schluessel
          ? 'bg-accent-500 font-semibold text-accent-ink'
          : 'border border-border bg-surface-2/60 text-muted hover:text-text'}"
      >
        {#if e.vertraulich}<Icon name="lock" size={13} />{:else}<span class="size-2 shrink-0 rounded-full" style="background-color:{inhaltsfarbe(e.name)}" aria-hidden="true"></span>{/if}{e.name}
        {#if e.offen > 0}<span class="font-mono text-xs font-bold {bereich === e.schluessel ? '' : 'text-akzent'}">{e.offen > 99 ? '99+' : e.offen}</span>{/if}
      </button>
    {/each}
  </div>

  {#if data.fehler.bff}
    <FehlerZustand ursache="Die Aufgaben sind gerade nicht erreichbar." />
  {/if}
  {#if fehlermeldung}
    <p class="rounded-lg border border-fehler/40 bg-fehler/10 px-3 py-2 text-sm">{fehlermeldung}</p>
  {/if}

  <!-- Suche, daneben das Filter-Menue -->
  <div class="relative flex items-center gap-2">
    <div class="flex min-h-11 min-w-0 flex-1 items-center gap-2 rounded-full border border-border-stark bg-surface px-4 focus-within:border-accent-500">
      <span class="text-muted"><Icon name="search" size={15} /></span>
      <input bind:value={suche} placeholder="Suchen" aria-label="Aufgaben durchsuchen" class="min-w-0 flex-1 bg-transparent text-sm outline-none" />
      {#if suche}
        <button type="button" onclick={() => (suche = '')} class="text-muted hover:text-text" aria-label="Suche leeren"><Icon name="x" size={14} /></button>
      {/if}
    </div>
    <button
      type="button"
      onclick={() => (filterOffen = !filterOffen)}
      aria-expanded={filterOffen}
      class="grid size-11 shrink-0 place-items-center rounded-full border border-border-stark {gefiltert ? 'text-akzent' : 'text-muted hover:text-text'}"
      aria-label="Filter"><Icon name="filter" size={16} /></button
    >
    {#if filterOffen}
      <div class="absolute top-12 right-0 z-20 w-72 space-y-3 rounded-xl border border-border-stark bg-surface p-3 shadow-xl">
        <label class="block space-y-1">
          <span class="feldkopf !text-muted">Sortieren nach</span>
          <select bind:value={sortierung} class="w-full rounded-md border border-border-stark bg-surface-2 px-2 py-1.5 text-sm">
            {#each Object.entries(SORTIERUNG_NAME) as [wert, name] (wert)}<option value={wert}>{name}</option>{/each}
          </select>
        </label>
        <label class="block space-y-1">
          <span class="feldkopf !text-muted">Priorität</span>
          <select bind:value={prio} class="w-full rounded-md border border-border-stark bg-surface-2 px-2 py-1.5 text-sm">
            <option value="">Jede Priorität</option>
            {#each PRIORITAETEN as p (p)}<option value={p}>{PRIO_STIL[p]?.label}</option>{/each}
          </select>
        </label>
        {#if data.projekte.length > 0}
          <label class="block space-y-1">
            <span class="feldkopf !text-muted">Projekt</span>
            <select bind:value={projekt} class="w-full rounded-md border border-border-stark bg-surface-2 px-2 py-1.5 text-sm">
              <option value="">Jedes Projekt</option>
              <ProjektOptionen projekte={data.projekte} praefix="" />
            </select>
          </label>
        {/if}
        <button type="button" onclick={() => (filterOffen = false)} class="w-full rounded-md border border-border px-3 py-1.5 text-sm text-muted hover:text-text">Fertig</button>
      </div>
    {/if}
  </div>

  {#if gefiltert}
    <div class="flex flex-wrap gap-2">
      {#if prio}
        <button type="button" onclick={() => (prio = '')} class="inline-flex items-center gap-1.5 rounded-full bg-accent-500 px-3 py-1 text-sm text-accent-ink"
          >Priorität {PRIO_STIL[prio]?.label} <Icon name="x" size={13} /></button
        >
      {/if}
      {#if projekt}
        <button type="button" onclick={() => (projekt = '')} class="inline-flex items-center gap-1.5 rounded-full bg-accent-500 px-3 py-1 text-sm text-accent-ink"
          >{data.projekte.find((p) => (p.slug ?? p.id) === projekt)?.name ?? projekt} <Icon name="x" size={13} /></button
        >
        {#if hatUnterprojekte}
          <button
            type="button"
            onclick={() => (nurDieses = !nurDieses)}
            aria-pressed={nurDieses}
            class="rounded-full border px-3 py-1 text-sm {nurDieses ? 'border-accent-500 text-akzent' : 'border-border-stark text-muted hover:text-text'}">nur dieses</button
          >
        {/if}
      {/if}
    </div>
  {/if}

  {#if gezeigt.length === 0 && warten.length === 0}
    <LeerZustand
      icon={suchend ? 'search' : 'list-todo'}
      text={gefiltert ? 'Kein Treffer für diese Filter.' : suchend ? 'Nichts gefunden.' : bereich ? 'In diesem Bereich ist nichts offen.' : 'Keine offene Aufgabe.'}
      knopf={gefiltert
        ? { label: 'Filter entfernen', onclick: () => { prio = ''; projekt = ''; } }
        : suchend
          ? { label: 'Suche leeren', onclick: () => (suche = '') }
          : undefined}
    />
  {:else}
    {#if gezeigt.length > 0}
      <h2 class="flex items-baseline justify-between">
        <span class="feldkopf">{suchend ? 'Treffer' : 'Offen'}</span>
        <span class="font-mono text-xs text-muted">{gezeigt.length} · {SORTIERUNG_KOPF[sortierung]}</span>
      </h2>
      <ul class="space-y-1.5">
        {#each gezeigt as a (a.id)}
          <AufgabeZeile aufgabe={a} {heute} {...zeile(a)} zeigeAlter zeigeBereich={bereich === null || bereich === BEREICH_PROJEKTE} oeffnen={(x) => (gewaehlt = x)} />
        {/each}
      </ul>
    {/if}
    {#if warten.length > 0}
      <h2>
        <button
          type="button"
          onclick={() => (warteOffen = !warteOffen)}
          disabled={suchend}
          aria-expanded={warteAuf}
          class="flex min-h-11 w-full items-baseline justify-between rounded-md text-left hover:text-text disabled:cursor-default"
        >
          <span class="feldkopf">Wartet</span>
          <span class="font-mono text-xs text-muted"
            >{warten.length} · {suchend ? 'nach Wiedervorlage' : warteAuf ? 'einklappen' : 'zeigen'}</span
          >
        </button>
      </h2>
      {#if warteAuf}
        <ul class="space-y-1.5">
          {#each warten as a (a.id)}
            <AufgabeZeile
              aufgabe={a}
              {heute}
              {...zeile(a)}
              wartet={etikett(a)}
              zeigeAlter
              zeigeBereich={bereich === null || bereich === BEREICH_PROJEKTE}
              oeffnen={(x) => (gewaehlt = x)}
            />
          {/each}
        </ul>
      {/if}
    {/if}
  {/if}
</div>

<AufgabeDialog
  offen={bearbeitet !== null}
  aufgabe={bearbeitet}
  projekte={data.projekte}
  listen={data.listen}
  notizen={notizenZu}
  {notizenBasis}
  {heute}
  fehler={fehlermeldung}
  schliessen={() => (gewaehlt = null)}
/>
