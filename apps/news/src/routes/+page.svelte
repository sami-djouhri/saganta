<script lang="ts">
  import { enhance } from '$app/forms';
  import { FehlerZustand, Icon, kalenderCaptureUrl, LeerZustand } from '@saganta/ui';
  import {
    adresse,
    reiter,
    storyZustand,
    zustandsZiel,
    type LeserArtikel,
  } from '#lib/ansicht.ts';
  import type { PageData } from './$types';

  interface Props {
    data: PageData;
  }
  let { data }: Props = $props();

  function fmtDate(iso: string | null): string {
    if (!iso) return '';
    // Die Engine liefert naive UTC-Zeiten; ohne Z deutete der Browser sie als Ortszeit.
    const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);
    // timeZone pinnen: der SSR-Container läuft auf UTC, der Browser auf Berlin.
    return d.toLocaleString('de-DE', {
      day: '2-digit',
      month: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      timeZone: 'Europe/Berlin',
    });
  }

  function kurz(s: string | null): string {
    if (!s) return '';
    const text = s.replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim();
    return text.length > 280 ? `${text.slice(0, 280)}…` : text;
  }

  const f = $derived(data.filter);
  const themen = $derived(reiter(data.profil, f.thema));
  const themaName = (id: string) => data.profil?.themen_namen[id] ?? id;

  function chip(aktiv: boolean): string {
    return `rounded-full border px-3 py-1 ${
      aktiv ? 'border-accent-500 text-akzent' : 'border-border-stark text-muted hover:text-text'
    }`;
  }
  const knopf =
    'inline-flex min-h-11 items-center gap-1.5 rounded border border-border-stark px-2 py-1 text-xs transition-colors duration-fast ease-saganta sm:min-h-0';
</script>

<svelte:head>
  <title>Saganta Nachrichten</title>
</svelte:head>

{#snippet aktionen(art: 'stories' | 'artikel', id: number, titel: string, gelesen: boolean, gemerkt: boolean, daumen: number)}
  <div class="mt-3 flex flex-wrap items-center gap-2">
    <form method="POST" action="?/zustand" use:enhance>
      <input type="hidden" name="art" value={art} />
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="feld" value="gemerkt" />
      <input type="hidden" name="wert" value={(!gemerkt).toString()} />
      <button type="submit" class="{knopf} {gemerkt ? 'text-kupfer' : 'text-muted hover:text-text'}">
        <Icon name="bookmark" size={13} filled={gemerkt} />
        {gemerkt ? 'Gemerkt' : 'Merken'}
      </button>
    </form>
    <form method="POST" action="?/zustand" use:enhance>
      <input type="hidden" name="art" value={art} />
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="feld" value="gelesen" />
      <input type="hidden" name="wert" value={(!gelesen).toString()} />
      <button type="submit" class="{knopf} text-muted hover:text-text">
        <Icon name={gelesen ? 'rotate-ccw' : 'check'} size={13} />
        {gelesen ? 'Ungelesen' : 'Gelesen'}
      </button>
    </form>
    <!-- Daumen lernen in der Engine regelbasiert (Thema und Quelle), ohne LLM. -->
    <form method="POST" action="?/zustand" use:enhance>
      <input type="hidden" name="art" value={art} />
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="feld" value="daumen" />
      <input type="hidden" name="wert" value={daumen === 1 ? '0' : '1'} />
      <button
        type="submit"
        class="{knopf} {daumen === 1 ? 'text-akzent' : 'text-muted hover:text-text'}"
        aria-pressed={daumen === 1}
      >
        Mehr davon
      </button>
    </form>
    <form method="POST" action="?/zustand" use:enhance>
      <input type="hidden" name="art" value={art} />
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="feld" value="daumen" />
      <input type="hidden" name="wert" value={daumen === -1 ? '0' : '-1'} />
      <button
        type="submit"
        class="{knopf} {daumen === -1 ? 'text-kupfer' : 'text-muted hover:text-text'}"
        aria-pressed={daumen === -1}
      >
        Weniger davon
      </button>
    </form>
    <a
      href={kalenderCaptureUrl(titel)}
      class="{knopf} min-w-11 justify-center text-muted hover:text-akzent-stark sm:min-w-0"
      title="Im Kalender notieren"
      aria-label="Im Kalender notieren"
    >
      <Icon name="calendar" size={13} />
    </a>
  </div>
{/snippet}

{#snippet merkmale(themenListe: string[], wohnort: string | null, warum: string[])}
  <div class="mt-2 flex flex-wrap gap-1.5 font-mono text-xs text-muted">
    {#each themenListe as t (t)}
      <span class="rounded-full border border-border px-2 py-0.5">{themaName(t)}</span>
    {/each}
    {#if wohnort}
      <span class="rounded-full border border-accent-500/50 px-2 py-0.5 text-akzent">{wohnort}</span>
    {/if}
    {#each warum.filter((w) => w !== wohnort) as w (w)}
      <span class="px-1 py-0.5">{w}</span>
    {/each}
  </div>
{/snippet}

{#snippet artikelKarte(a: LeserArtikel)}
  <li class="rounded-lg border border-border bg-surface-2 p-4 {a.gelesen ? 'opacity-60' : ''}">
    <div class="flex items-baseline justify-between gap-2">
      <span class="font-mono text-xs uppercase tracking-wider text-muted">{a.quelle}</span>
      <span class="font-mono text-xs text-muted">{fmtDate(a.erschienen)}</span>
    </div>
    <a
      href={a.url}
      target="_blank"
      rel="noopener noreferrer"
      class="mt-1 block font-display text-xl leading-snug hover:text-akzent-stark"
    >
      {a.titel}
    </a>
    {#if a.kurztext}
      <p class="mt-1 text-sm text-muted">{kurz(a.kurztext)}</p>
    {/if}
    {@render merkmale(a.themen, a.wohnort, a.warum)}
    {@render aktionen('artikel', a.id, a.titel, a.gelesen, a.gemerkt, a.daumen)}
  </li>
{/snippet}

<section class="space-y-6">
  <header class="space-y-2">
    <p class="font-mono text-sm uppercase tracking-widest text-muted">Saganta · Nachrichten</p>
    <h1 class="font-display text-4xl leading-tight">Was heute wichtig ist.</h1>
    <p class="text-muted">
      {data.gesamt}
      {f.ansicht === 'stories' ? (data.gesamt === 1 ? 'Meldung' : 'Meldungen') : 'Artikel'}{f.gemerkt
        ? ' · nur gemerkte'
        : ''}{f.ungelesen ? ' · nur ungelesene' : ''}{f.thema ? ` · ${themaName(f.thema)}` : ''}.
    </p>
  </header>

  <nav class="space-y-3 text-sm" aria-label="Filter">
    <div class="flex flex-wrap items-center gap-2">
      <a href={adresse(f, { ansicht: 'stories', gemerkt: false })} class={chip(f.ansicht === 'stories')}>
        Meldungen
      </a>
      <a href={adresse(f, { ansicht: 'artikel', gemerkt: false })} class={chip(f.ansicht === 'artikel' && !f.gemerkt)}>
        Einzelne Artikel
      </a>
      <a href={adresse(f, { gemerkt: !f.gemerkt })} class="inline-flex items-center gap-1 {chip(f.gemerkt)}">
        <Icon name="bookmark" size={13} filled={f.gemerkt} /> Gemerkt
      </a>
      <a href={adresse(f, { ungelesen: !f.ungelesen })} class={chip(f.ungelesen)}>Nur ungelesene</a>
    </div>
    {#if themen.length}
      <div class="flex flex-wrap items-center gap-2">
        <a href={adresse(f, { thema: '' })} class={chip(!f.thema)}>Alle Themen</a>
        {#each themen as t (t.id)}
          <a href={adresse(f, { thema: t.id })} class={chip(f.thema === t.id)}>{t.name}</a>
        {/each}
      </div>
    {/if}
  </nav>

  {#if data.fehler}
    <FehlerZustand ursache="Der Nachrichtendienst ist gerade nicht erreichbar." href={adresse(f)} />
  {:else if data.gesamt === 0}
    {#if f.gemerkt}
      <LeerZustand
        text="Noch nichts gemerkt."
        icon="bookmark"
        knopf={{ label: 'Zu den Meldungen', href: adresse(f, { gemerkt: false }) }}
      />
    {:else if f.ungelesen}
      <LeerZustand
        text="Alles gelesen."
        icon="circle-check"
        knopf={{ label: 'Auch gelesene zeigen', href: adresse(f, { ungelesen: false }) }}
      />
    {:else if f.thema}
      <LeerZustand
        text="Keine Meldungen in diesem Filter."
        icon="newspaper"
        knopf={{ label: 'Alle Themen', href: adresse(f, { thema: '' }) }}
      />
    {:else}
      <LeerZustand text="Keine Meldungen in diesem Filter." icon="newspaper" />
    {/if}
  {/if}

  {#if f.ansicht === 'stories'}
    <ul class="space-y-3">
      {#each data.stories as s, i (s.story_id ?? `a${s.artikel[0]?.id ?? i}`)}
        {const z = $derived(storyZustand(s))}
        {const ziel = $derived(zustandsZiel(s))}
        {const haupt = $derived(s.artikel[0])}
        <li class="rounded-lg border border-border bg-surface-2 p-4 {s.gelesen ? 'opacity-60' : ''}">
          <div class="flex items-baseline justify-between gap-2">
            <span class="font-mono text-xs uppercase tracking-wider text-muted">
              {s.quellen_zahl === 1 ? haupt?.quelle : `${s.quellen_zahl} Quellen`}
            </span>
            <span class="font-mono text-xs text-muted">{fmtDate(haupt?.erschienen ?? null)}</span>
          </div>
          {#if haupt}
            <a
              href={haupt.url}
              target="_blank"
              rel="noopener noreferrer"
              class="mt-1 block font-display text-xl leading-snug hover:text-akzent-stark"
            >
              {s.titel}
            </a>
          {:else}
            <p class="mt-1 font-display text-xl leading-snug">{s.titel}</p>
          {/if}
          {#if s.kurztext}
            <p class="mt-1 text-sm text-muted">{kurz(s.kurztext)}</p>
          {/if}
          {@render merkmale(s.themen, s.wohnort, s.warum)}
          {#if s.artikel.length > 1}
            <details class="mt-2 text-sm">
              <summary class="cursor-pointer text-muted hover:text-text">
                Alle {s.artikel.length} Artikel
              </summary>
              <ul class="mt-2 space-y-1">
                {#each s.artikel as a (a.id)}
                  <li class={a.gelesen ? 'opacity-60' : ''}>
                    <span class="font-mono text-xs uppercase tracking-wider text-muted">{a.quelle}</span>
                    <a href={a.url} target="_blank" rel="noopener noreferrer" class="ml-2 hover:text-akzent-stark">
                      {a.titel}
                    </a>
                  </li>
                {/each}
              </ul>
            </details>
          {/if}
          {#if ziel}
            {@render aktionen(ziel.art, ziel.id, s.titel, s.gelesen, z.gemerkt, z.daumen)}
          {/if}
        </li>
      {/each}
    </ul>
  {:else}
    <ul class="space-y-3">
      {#each data.artikel as a (a.id)}
        {@render artikelKarte(a)}
      {/each}
    </ul>
  {/if}
</section>
