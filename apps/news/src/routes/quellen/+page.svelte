<script lang="ts">
  import { enhance } from '$app/forms';
  import { Icon } from '@saganta/ui';
  import { STATUS_TEXT, kategorien } from '$lib/einstellungen';
  import type { ActionData, PageData } from './$types';

  interface Props {
    data: PageData;
    form: ActionData;
  }
  let { data, form }: Props = $props();

  const vorschlaege = $derived(kategorien(data.quellen));
  const aktiv = $derived(data.quellen.filter((q) => q.is_active).length);

  function fmtDate(iso: string | null): string {
    if (!iso) return 'nie';
    const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);
    return d.toLocaleString('de-DE', {
      day: '2-digit',
      month: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      timeZone: 'Europe/Berlin',
    });
  }

  function statusFarbe(s: string): string {
    if (s === 'stale' || s === 'empty') return 'text-kupfer';
    if (s === 'ok') return 'text-akzent';
    return 'text-muted';
  }
  const feld =
    'rounded border border-border-stark bg-surface px-2 py-1 text-sm focus:border-accent-500 focus:outline-none';
  const knopf = 'rounded border border-border-stark px-2 py-1 text-xs text-muted hover:text-text';
</script>

<svelte:head>
  <title>Quellen · Nachrichten · Saganta</title>
</svelte:head>

<section class="space-y-6">
  <header class="space-y-2">
    <p class="font-mono text-sm uppercase tracking-widest text-muted">
      <a href="/einstellungen" class="hover:text-text">Einstellungen</a> · Quellen
    </p>
    <h1 class="font-display text-4xl leading-tight">Quellen</h1>
    <p class="text-muted">
      {aktiv} von {data.quellen.length} eingeschaltet{data.verstummt ? `, ${data.verstummt} verstummt` : ''}{data.leer
        ? `, ${data.leer} ohne Artikel`
        : ''}.
    </p>
    <p class="text-sm text-muted">
      Dieselben Quellen lesen Herb, Gartiko und der PARTEI-Bot: eine abgeschaltete Quelle fehlt
      auch dort. Name und Adresse lassen sich deshalb hier nicht ändern, die Artikel hängen am
      Namen.
    </p>
  </header>

  {#if form && 'fehler' in form && form.fehler}
    <div class="rounded border border-warm-500/40 bg-warm-500/10 p-3 text-sm">{form.fehler}</div>
  {:else if form && 'angelegt' in form}
    <div class="rounded border border-accent-500/40 p-3 text-sm text-akzent">
      Angelegt. Der nächste Abholerlauf holt die ersten Artikel.
    </div>
  {/if}

  <details class="rounded-lg border border-border bg-surface-2 p-5" open={!!(form && 'neu' in form)}>
    <summary class="cursor-pointer font-display text-xl">Quelle anlegen</summary>
    <form method="POST" action="?/anlegen" use:enhance class="mt-4 grid gap-3 sm:grid-cols-2">
      <label class="flex flex-col gap-1 text-sm">
        Name
        <input name="name" required maxlength="200" class={feld} />
      </label>
      <label class="flex flex-col gap-1 text-sm">
        Adresse des Feeds
        <input name="url" type="url" required placeholder="https://…" class="{feld} font-mono" />
      </label>
      <label class="flex flex-col gap-1 text-sm">
        Art
        <select name="feed_type" class={feld}>
          <option value="rss">RSS / Atom</option>
          <option value="youtube">YouTube</option>
          <option value="mastodon">Mastodon</option>
        </select>
      </label>
      <label class="flex flex-col gap-1 text-sm">
        Kategorie
        <input name="category" list="kategorien" class="{feld} font-mono" />
        <datalist id="kategorien">
          {#each vorschlaege as k (k)}
            <option value={k}></option>
          {/each}
        </datalist>
        <span class="text-xs text-muted">Daraus leitet die Engine die Themen ab; eine neue Kategorie trifft kein Thema.</span>
      </label>
      <label class="flex flex-col gap-1 text-sm">
        Gewicht (1 bis 10)
        <input name="weight" type="number" min="1" max="10" value="5" class="{feld} w-20" />
      </label>
      <label class="flex items-center gap-2 self-end text-sm">
        <input type="checkbox" name="is_local" class="size-4 accent-accent-500" />
        Lokale Quelle
      </label>
      <div class="sm:col-span-2">
        <button
          type="submit"
          class="inline-flex items-center gap-2 rounded-md bg-accent-500 px-4 py-2 text-sm font-medium text-accent-ink hover:bg-accent-400"
        >
          <Icon name="plus" size={16} /> Anlegen
        </button>
      </div>
    </form>
  </details>

  <ul class="space-y-2">
    {#each data.quellen as q (q.id)}
      <li class="rounded-lg border border-border bg-surface-2 p-4 {q.is_active ? '' : 'opacity-60'}">
        <div class="flex flex-wrap items-baseline justify-between gap-2">
          <span class="font-medium">{q.name}</span>
          <span class="font-mono text-xs {statusFarbe(q.status)}">{STATUS_TEXT[q.status] ?? q.status}</span>
        </div>
        <div class="mt-1 truncate font-mono text-xs text-muted" title={q.url}>{q.url}</div>
        <div class="mt-2 flex flex-wrap gap-x-4 gap-y-1 font-mono text-xs text-muted">
          <span>{q.feed_type}</span>
          {#if q.category}<span>{q.category}</span>{/if}
          {#if q.is_local}<span>lokal</span>{/if}
          <span>{q.article_count} Artikel</span>
          <span>zuletzt {fmtDate(q.latest_fetched_at)}</span>
        </div>
        <div class="mt-3 flex flex-wrap items-center gap-2">
          <form method="POST" action="?/aendern" use:enhance>
            <input type="hidden" name="id" value={q.id} />
            <input type="hidden" name="is_active" value={(!q.is_active).toString()} />
            <button type="submit" class={knopf}>{q.is_active ? 'Abschalten' : 'Einschalten'}</button>
          </form>
          <form method="POST" action="?/aendern" use:enhance class="flex items-center gap-1">
            <input type="hidden" name="id" value={q.id} />
            <label class="text-xs text-muted" for="gewicht-{q.id}">Gewicht</label>
            <input
              id="gewicht-{q.id}"
              name="weight"
              type="number"
              min="1"
              max="10"
              value={q.weight}
              class="{feld} w-16 py-0.5 text-xs"
            />
            <button type="submit" class={knopf}>Setzen</button>
          </form>
        </div>
      </li>
    {/each}
  </ul>
</section>
