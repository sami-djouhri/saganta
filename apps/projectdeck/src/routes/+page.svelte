<script lang="ts">
  import { page } from '$app/state';
  import { FehlerZustand, LeerZustand, inhaltsfarbe } from '@saganta/ui';
  import ZeitleisteListe from '#lib/components/ZeitleisteListe.svelte';
  import { bewegtText, dieseWoche, wannText } from '#lib/lage.ts';
  import type { PageData } from './$types';

  let { data }: { data: PageData } = $props();
  const host = $derived(page.url.host);

  const SEVERITY: Record<string, string> = {
    critical: 'text-fehler',
    warn: 'text-warnung',
    info: 'text-info',
  };
  const STUFE: Record<string, string> = { critical: 'Kritisch', warn: 'Achtung', info: 'Info' };

  // Wie in der App (LageAnsicht.kt): sechs Eintraege, der Rest steht in der Zeitleiste.
  const WOCHE_AUF_START = 6;

  const lage = $derived(data.lage);
  const woche = $derived(lage ? dieseWoche(lage.zeitleiste, lage.heute) : []);
  const offen = $derived(lage?.karten.reduce((n, k) => n + k.offen, 0) ?? 0);
  const ueberfaellig = $derived(lage?.karten.reduce((n, k) => n + k.ueberfaellig, 0) ?? 0);
  const projektName = (slug: string) => lage?.projekte[slug]?.name ?? slug;
  const euro = (cent: number) => (cent / 100).toLocaleString('de-DE', { style: 'currency', currency: 'EUR' });
  const unterprojekteText = (n: number) => (n === 1 ? '1 Unterprojekt' : `${n} Unterprojekte`);
</script>

{#if !lage}
  <h1 class="font-display text-2xl">Start</h1>
  <FehlerZustand ursache="Die Übersicht ist gerade nicht abrufbar, die Projekte sind nicht verloren." class="mt-4" />
{:else}
  <div class="flex flex-wrap items-baseline justify-between gap-3">
    <h1 class="font-display text-2xl">Start</h1>
    <a href="/aufgaben" class="text-sm {ueberfaellig ? 'text-fehler' : 'text-muted'} hover:text-text">
      {lage.karten.length} Projekte · {offen} offen{ueberfaellig ? ` · ${ueberfaellig} überfällig` : ''} · Offene Punkte →
    </a>
  </div>
  {#if lage.aufgaben_fehlen}
    <FehlerZustand ursache="Der Aufgaben-Dienst antwortet gerade nicht, die Zahlen fehlen." kompakt class="mt-3" />
  {/if}

  <div class="mt-6 flex items-baseline justify-between gap-3">
    <h2 class="font-display text-xl">Diese Woche</h2>
    <a href="/zeitleiste" class="text-sm text-muted hover:text-text">Zeitleiste</a>
  </div>
  {#if lage.termine_fehlen}
    <FehlerZustand ursache="Der Kalender antwortet gerade nicht, Termine fehlen." kompakt class="mt-2" />
  {/if}
  <div class="mt-3">
    {#if woche.length === 0}
      <LeerZustand text="In den nächsten sieben Tagen steht nichts an." kompakt />
    {:else}
      <ZeitleisteListe
        eintraege={woche.slice(0, WOCHE_AUF_START)}
        heute={lage.heute}
        {host}
        {projektName}
        zeigeProjekt={() => true}
      />
      {#if woche.length > WOCHE_AUF_START}
        <a href="/zeitleiste" class="mt-2 inline-block text-xs text-muted hover:text-text">und {woche.length - WOCHE_AUF_START} weitere in der Zeitleiste</a>
      {/if}
    {/if}
  </div>

  <h2 class="mt-10 font-display text-xl">Projekte</h2>
  {#if lage.karten.length === 0}
    <LeerZustand text="Noch kein Projekt." icon="folder" class="mt-3" />
  {:else}
    <!-- Reihenfolge vom Dienst: ueberfaellig, hoch, was bald ansteht, Name. -->
    <div class="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {#each lage.karten as k (k.id)}
        <a
          href={`/projekte/${k.slug}`}
          class="group flex flex-col gap-1.5 rounded-lg border border-border bg-surface-2/40 p-4 transition-colors hover:border-accent-500/60"
        >
          <div class="flex items-start justify-between gap-2">
            <span class="flex min-w-0 items-center gap-2 font-medium leading-tight group-hover:text-text">
              <span class="size-2.5 shrink-0 rounded-full" style="background-color:{inhaltsfarbe(k.slug)}" aria-hidden="true"></span>
              <span class="truncate">{k.name}</span>
            </span>
            <span class="flex shrink-0 gap-1 text-xs">
              {#if k.ueberfaellig}<span class="rounded bg-surface px-1.5 py-0.5 text-fehler">{k.ueberfaellig} überfällig</span>{/if}
              {#if k.hoch}<span class="rounded bg-surface px-1.5 py-0.5 text-akzent">{k.hoch} hoch</span>{/if}
            </span>
          </div>
          <p class="line-clamp-2 text-sm {k.schritt ? '' : 'text-muted'}">{k.schritt ? `→ ${k.schritt}` : 'Kein nächster Schritt'}</p>
          {#if k.schritt_projekt}
            <span class="truncate text-xs text-muted">in {projektName(k.schritt_projekt)}</span>
          {/if}
          {#if k.naechstes}
            <span class="truncate text-xs text-muted">
              {wannText(k.naechstes.datum, lage.heute)}{k.naechstes.uhrzeit ? ` ${k.naechstes.uhrzeit}` : ''}: {k.naechstes.titel}
            </span>
          {/if}
          <span class="mt-auto pt-1 text-xs text-muted">
            {[
              `${k.offen} offen`,
              k.erledigt_7 ? `${k.erledigt_7} erledigt in 7 Tagen` : null,
              k.unterprojekte ? unterprojekteText(k.unterprojekte) : null,
              bewegtText(k.zuletzt_bewegt, lage.heute) ? `bewegt ${bewegtText(k.zuletzt_bewegt, lage.heute)}` : null,
              k.budget?.rest_cent != null ? `Rest ${euro(k.budget.rest_cent)}` : null,
            ]
              .filter(Boolean)
              .join(' · ')}
          </span>
        </a>
      {/each}
    </div>
  {/if}
{/if}

<h2 class="mt-10 font-display text-xl">Hinweise</h2>
{#if data.befundeFehlen}
  <FehlerZustand ursache="Die Hinweise sind gerade nicht abrufbar." kompakt class="mt-2" />
{:else if data.befunde.length === 0}
  <LeerZustand text="Keine offenen Hinweise." kompakt class="mt-2" />
{:else}
  <ul class="mt-3 divide-y divide-border rounded-lg border border-border">
    {#each data.befunde as f, i (i)}
      <li class="flex items-start gap-3 px-4 py-3 text-sm">
        <span class={`mt-0.5 shrink-0 text-xs font-medium ${SEVERITY[f.severity] ?? 'text-muted'}`}>{STUFE[f.severity] ?? f.severity}</span>
        <div class="min-w-0">
          <a href={`/projekte/${f.slug}`} class="font-medium hover:text-text">{f.name}</a>
          <span class="text-muted">: {f.message}</span>
        </div>
      </li>
    {/each}
  </ul>
{/if}
