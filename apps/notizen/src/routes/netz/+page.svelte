<script lang="ts">
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { Icon, LeerZustand, hausfarbe, inhaltsfarbe } from '@saganta/ui';
  import NetzKarte from '#lib/components/NetzKarte.svelte';
  import { mitNotizbuechern, type NetzKanteMitBuch, type NetzKnotenMitBuch } from '#lib/netz-layout.ts';
  import { ersterTag, geister, suchTreffer, umgebung, type Faerbung } from '#lib/netz-sicht.ts';
  import { netzErgaenzen } from '#lib/sicht/anzeige.ts';
  import { bestand } from '#lib/sicht/bestand.svelte.ts';
  import { tresor } from '#lib/sicht/tresor.svelte.ts';
  import type { PageData } from './$types';

  let { data: roh }: { data: PageData } = $props();

  // Private Notizen: Titel, Tags und [[ ]]-Kanten entstehen erst hier im Browser.
  $effect(() => {
    if (tresor.offen) void bestand.laden();
  });
  let data = $derived({
    ...roh,
    netz: netzErgaenzen(
      roh.netz,
      bestand.eintraege.filter((e) => roh.netz.knoten.some((k) => k.id === e.id && k.privat)),
      (t) => bestand.aufloesen(t),
    ),
  });

  let suche = $state('');
  let trefferStelle = $state(0);
  let ohneVerbindung = $state(true);
  let buecherZeigen = $state(true);
  let offeneZeigen = $state(false);
  let faerbung = $state<Faerbung>('buch');
  let filterBuch = $state<number | null>(null);
  let filterTag = $state<string | null>(null);
  // svelte-ignore state_referenced_locally
  let tiefe = $state(roh.tiefe);
  // svelte-ignore state_referenced_locally
  let auswahl = $state<number | null>(roh.fokus);
  let karte = $state<ReturnType<typeof NetzKarte> | null>(null);

  // Mittelpunkt der Umgebung: die gewählte Notiz, sonst die, aus der man kam.
  // Ein Notizbuch oder eine fehlende Notiz taugt nicht als Mitte.
  let anker = $state<number | null>(null);
  $effect(() => {
    if (auswahl !== null && auswahl > 0) anker = auswahl;
  });
  $effect(() => {
    if (anker === null && data.fokus) anker = data.fokus;
  });

  let buchFarbe = $derived(
    new Map(data.notizbuecher.filter((b) => b.farbe).map((b) => [b.id, hausfarbe(b.farbe as string)])),
  );
  let buchName = $derived(new Map(data.notizbuecher.map((b) => [b.id, b.name])));
  let alleTags = $derived(
    [...new Set(data.netz.knoten.flatMap((n) => n.tags ?? []))].sort((a, b) => a.localeCompare(b, 'de')),
  );

  type Gezeigt = NetzKnotenMitBuch & { tags?: string[] };
  let gezeigt: { knoten: Gezeigt[]; kanten: NetzKanteMitBuch[] } = $derived.by(() => {
    // 1. Filter nach Buch und Schlagwort, dann Einzelne ein/aus.
    let notizen: Gezeigt[] = data.netz.knoten.filter(
      (n) =>
        (filterBuch === null || n.notizbuch_id === filterBuch) &&
        (filterTag === null || (n.tags ?? []).includes(filterTag)),
    );
    if (!ohneVerbindung) notizen = notizen.filter((n) => n.grad > 0 || n.offene_verweise > 0 || n.id === anker);
    const drin = new Set(notizen.map((n) => n.id));
    let kanten: NetzKanteMitBuch[] = data.netz.kanten.filter((k) => drin.has(k.a) && drin.has(k.b));
    // 2. Fehlende Notizen als blasse Knoten.
    if (offeneZeigen) {
      const g = geister((data.netz.offene ?? []).filter((o) => drin.has(o.von)));
      notizen = [
        ...notizen,
        ...g.knoten.map((x) => ({
          ...x, notizbuch_id: null, archiviert: false, angeheftet: false, offene_verweise: 0, geist: true as const,
        })),
      ];
      kanten = [...kanten, ...g.kanten];
    }
    // 3. Umgebung: nur, was höchstens `tiefe` Schritte vom Anker weg ist.
    if (tiefe > 0 && anker !== null && notizen.some((n) => n.id === anker)) {
      const nah = umgebung(anker, kanten, tiefe);
      notizen = notizen.filter((n) => nah.has(n.id));
      kanten = kanten.filter((k) => nah.has(k.a) && nah.has(k.b));
    }
    // 4. Notizbücher als eigene Knoten, verbunden mit ihren gezeigten Notizen.
    return buecherZeigen ? mitNotizbuechern(notizen, kanten, data.notizbuecher) : { knoten: notizen, kanten };
  });

  function farbe(n: Gezeigt): string {
    if (n.geist) return 'var(--color-muted)';
    if (faerbung === 'tag' && !n.buch) {
      const t = ersterTag(n.tags);
      return t ? inhaltsfarbe(t) : 'var(--color-muted)';
    }
    return (n.notizbuch_id && buchFarbe.get(n.notizbuch_id)) || 'var(--color-akzent)';
  }

  let gewaehlt = $derived(gezeigt.knoten.find((n) => n.id === auswahl) ?? null);
  let nachbarn = $derived.by(() => {
    if (auswahl === null) return [];
    const ids = new Map<number, 'verbunden' | 'hin' | 'her' | 'buch' | 'drin' | 'offen'>();
    for (const k of gezeigt.kanten) {
      const wie = k.art === 'text' ? 'hin' : k.art === 'buch' ? 'drin' : k.art === 'offen' ? 'offen' : 'verbunden';
      if (k.a === auswahl) ids.set(k.b, wie);
      else if (k.b === auswahl) ids.set(k.a, wie === 'hin' ? 'her' : wie === 'drin' ? 'buch' : wie);
    }
    return gezeigt.knoten.filter((n) => ids.has(n.id)).map((n) => ({ ...n, wie: ids.get(n.id)! }));
  });
  const WIE = {
    verbunden: 'verbunden', hin: 'verweist darauf', her: 'verweist hierher', buch: 'Notizbuch', drin: '', offen: 'verweist auf eine fehlende',
  };

  let anzahlKanten = $derived(data.netz.kanten.length);
  let ohneAnzahl = $derived(data.netz.knoten.filter((n) => n.grad === 0).length);
  let offeneAnzahl = $derived(geister(data.netz.offene ?? []).knoten.length);

  let treffer = $derived(suchTreffer(gezeigt.knoten, suche));
  $effect(() => {
    void suche;
    trefferStelle = 0;
  });

  /** Enter springt zum nächsten Treffer, Umschalt+Enter zum vorigen. */
  function springen(schritt: number) {
    if (!treffer.length) return;
    const ziel = treffer[(trefferStelle + treffer.length) % treffer.length]!;
    auswahl = ziel;
    karte?.zentrieren(ziel);
    trefferStelle = (trefferStelle + schritt + treffer.length) % treffer.length;
  }

  function waehlen(id: number) {
    auswahl = id;
    karte?.zentrieren(id);
  }

  function archivUmschalten() {
    const ziel = new URL(page.url.href);
    if (data.archivierte) ziel.searchParams.delete('archiv');
    else ziel.searchParams.set('archiv', '1');
    goto(`${ziel.pathname}${ziel.search}`, { reset: false });
  }

  const chip =
    'shrink-0 rounded-full border px-3 py-1 text-sm whitespace-nowrap max-md:min-h-11 transition-colors';
  const an = 'border-akzent/70 bg-akzent/15 text-text';
  const aus = 'border-border-stark text-muted hover:text-text';
</script>

<svelte:head><title>Netz · Saganta Notizen</title></svelte:head>

<div class="flex flex-col gap-2">
  <div class="flex flex-wrap items-center gap-2">
    <h1 class="mr-2 font-display text-2xl">Netz</h1>
    <label class="relative min-w-48 flex-1">
      <span class="sr-only">Im Netz suchen</span>
      <span class="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-muted"><Icon name="search" size={14} /></span>
      <input
        bind:value={suche}
        onkeydown={(e) => e.key === 'Enter' && springen(e.shiftKey ? -1 : 1)}
        placeholder="Titel suchen, Enter springt zum nächsten"
        class="w-full rounded-md border border-border-stark bg-surface py-1.5 pr-24 pl-8 text-sm max-md:min-h-11"
      />
      {#if suche.trim()}
        <span class="absolute top-1/2 right-2 flex -translate-y-1/2 items-center gap-1 text-xs text-muted">
          {treffer.length === 0 ? 'kein Treffer' : treffer.length === 1 ? '1 Treffer' : `${treffer.length} Treffer`}
          {#if treffer.length > 1}
            <button type="button" class="rounded px-1.5 py-0.5 hover:bg-surface-2" aria-label="Voriger Treffer" onclick={() => springen(-1)}>↑</button>
            <button type="button" class="rounded px-1.5 py-0.5 hover:bg-surface-2" aria-label="Nächster Treffer" onclick={() => springen(1)}>↓</button>
          {/if}
        </span>
      {/if}
    </label>
  </div>

  <!-- Schalter in einer Zeile, die am Telefon wischt statt umzubrechen: so bleibt
       die Karte groß, und jeder Schalter ist eine volle Tippfläche. -->
  <div class="-mx-1 flex items-center gap-1.5 overflow-x-auto px-1 pb-1 md:flex-wrap" role="toolbar" aria-label="Netz filtern">
    <span class="shrink-0 text-xs text-muted">Umgebung</span>
    {#each [[0, 'Alles'], [1, '1 Schritt'], [2, '2 Schritte']] as [wert, name] (wert)}
      <button
        type="button"
        class="{chip} {tiefe === wert ? an : aus}"
        aria-pressed={tiefe === wert}
        disabled={wert !== 0 && anker === null}
        title={wert !== 0 && anker === null ? 'Erst eine Notiz antippen' : undefined}
        onclick={() => {
          tiefe = wert as number;
          if (anker !== null) setTimeout(() => karte?.einpassen(), 0);
        }}>{name}</button
      >
    {/each}
    <span class="mx-1 h-5 w-px shrink-0 bg-border" aria-hidden="true"></span>
    <span class="shrink-0 text-xs text-muted">Farbe</span>
    <button type="button" class="{chip} {faerbung === 'buch' ? an : aus}" aria-pressed={faerbung === 'buch'} onclick={() => (faerbung = 'buch')}>Notizbuch</button>
    <button type="button" class="{chip} {faerbung === 'tag' ? an : aus}" aria-pressed={faerbung === 'tag'} onclick={() => (faerbung = 'tag')}>Schlagwort</button>
    <span class="mx-1 h-5 w-px shrink-0 bg-border" aria-hidden="true"></span>
    {#if data.notizbuecher.length}
      <select
        class="shrink-0 rounded-full border border-border-stark bg-surface px-3 py-1 text-sm max-md:min-h-11 {filterBuch !== null ? 'text-text' : 'text-muted'}"
        aria-label="Nur ein Notizbuch"
        bind:value={filterBuch}
      >
        <option value={null}>Alle Bücher</option>
        {#each data.notizbuecher as b (b.id)}<option value={b.id}>{b.name}</option>{/each}
      </select>
    {/if}
    {#if alleTags.length}
      <select
        class="shrink-0 rounded-full border border-border-stark bg-surface px-3 py-1 text-sm max-md:min-h-11 {filterTag !== null ? 'text-text' : 'text-muted'}"
        aria-label="Nur ein Schlagwort"
        bind:value={filterTag}
      >
        <option value={null}>Alle Schlagwörter</option>
        {#each alleTags as t (t)}<option value={t}>#{t}</option>{/each}
      </select>
    {/if}
    <button type="button" class="{chip} {ohneVerbindung ? an : aus}" aria-pressed={ohneVerbindung} onclick={() => (ohneVerbindung = !ohneVerbindung)}>Einzelne ({ohneAnzahl})</button>
    <button type="button" class="{chip} {offeneZeigen ? an : aus}" aria-pressed={offeneZeigen} onclick={() => (offeneZeigen = !offeneZeigen)}>Fehlende ({offeneAnzahl})</button>
    {#if data.notizbuecher.length}
      <button type="button" class="{chip} {buecherZeigen ? an : aus}" aria-pressed={buecherZeigen} onclick={() => (buecherZeigen = !buecherZeigen)}>Bücher</button>
    {/if}
    <button type="button" class="{chip} {data.archivierte ? an : aus}" aria-pressed={data.archivierte} onclick={archivUmschalten}>Archiv</button>
  </div>

  <div class="grid gap-3 lg:grid-cols-[1fr_18rem]">
    <div class="netz-flaeche relative h-[62dvh] min-h-80 overflow-hidden rounded-lg border border-border-stark lg:h-[70dvh]">
      {#if data.netz.knoten.length === 0}
        <LeerZustand text="Noch keine Notizen." icon="file-text" knopf={{ label: 'Notiz anlegen', href: '/' }} class="h-full justify-center" />
      {:else if gezeigt.knoten.length === 0}
        <LeerZustand text="Kein Treffer für diesen Filter." icon="search" class="h-full justify-center" />
      {:else}
        <NetzKarte bind:this={karte} bind:auswahl knoten={gezeigt.knoten} kanten={gezeigt.kanten} {farbe} {suche} fokus={data.fokus} />
      {/if}
      {#if tiefe > 0 && anker !== null}
        <p class="pointer-events-none absolute top-2 left-2 rounded-md bg-surface/85 px-2 py-1 text-xs text-muted">
          Umgebung von „{gezeigt.knoten.find((n) => n.id === anker)?.titel || 'Ohne Titel'}“
        </p>
      {/if}
    </div>

    <aside class="flex flex-col gap-3 text-sm">
      {#if gewaehlt?.buch}
        <section class="rounded-lg border border-akzent/60 p-3 shadow-[0_0_18px_-6px_var(--color-akzent)]">
          <p class="text-xs uppercase tracking-wide text-muted">Notizbuch</p>
          <h2 class="font-semibold break-words">{gewaehlt.titel}</h2>
          <p class="mt-1 text-xs text-muted">{gewaehlt.grad === 1 ? '1 Notiz' : `${gewaehlt.grad} Notizen`} im Netz</p>
          <div class="mt-3 flex flex-wrap gap-2">
            <a href="/?buch={gewaehlt.notizbuch_id}" class="inline-flex min-h-11 items-center gap-1.5 rounded-md bg-accent-500 px-3 font-medium text-accent-ink md:min-h-9">
              <Icon name="folder" size={14} /> Notizen ansehen
            </a>
            <button type="button" class="inline-flex min-h-11 items-center rounded-md border border-border-stark px-3 md:min-h-9" onclick={() => (filterBuch = gewaehlt?.notizbuch_id ?? null)}>Nur dieses Buch</button>
          </div>
        </section>
      {:else if gewaehlt?.geist}
        <section class="rounded-lg border border-dashed border-border-stark p-3">
          <p class="text-xs uppercase tracking-wide text-muted">Fehlt noch</p>
          <h2 class="font-semibold break-words">{gewaehlt.titel}</h2>
          <p class="mt-1 text-xs text-muted">
            {gewaehlt.grad === 1 ? '1 Notiz verweist' : `${gewaehlt.grad} Notizen verweisen`} darauf, angelegt ist sie noch nicht.
          </p>
          <p class="mt-2 text-xs text-muted">Anlegen: eine dieser Notizen öffnen und auf den Verweis tippen.</p>
          <ul class="mt-2 flex flex-col gap-0.5">
            {#each nachbarn as n (n.id)}
              <li>
                <a href="/notiz/{n.id}" class="flex w-full items-baseline gap-2 rounded-md px-2 py-1.5 hover:bg-surface-2 max-md:min-h-11">
                  <Icon name="file-text" size={13} /><span class="min-w-0 flex-1 truncate">{n.titel || 'Ohne Titel'}</span>
                </a>
              </li>
            {/each}
          </ul>
        </section>
      {:else if gewaehlt}
        <section class="rounded-lg border border-akzent/60 p-3 shadow-[0_0_18px_-6px_var(--color-akzent)]">
          <h2 class="font-semibold break-words">{gewaehlt.titel || 'Ohne Titel'}</h2>
          <p class="mt-1 text-xs text-muted">
            {gewaehlt.notizbuch_id ? (buchName.get(gewaehlt.notizbuch_id) ?? 'Notizbuch') : 'Ohne Notizbuch'}
            · {gewaehlt.grad === 1 ? '1 Verbindung' : `${gewaehlt.grad} Verbindungen`}
            {#if gewaehlt.archiviert}· Archiv{/if}
          </p>
          {#if gewaehlt.tags?.length}
            <p class="mt-1 flex flex-wrap gap-1">
              {#each gewaehlt.tags as t (t)}
                <button type="button" class="rounded-full px-2 py-0.5 text-xs hover:underline" style="color: {inhaltsfarbe(t)}" onclick={() => (filterTag = t)}>#{t}</button>
              {/each}
            </p>
          {/if}
          {#if gewaehlt.offene_verweise}
            <p class="mt-1 text-xs text-muted">
              {gewaehlt.offene_verweise === 1 ? '1 Verweis' : `${gewaehlt.offene_verweise} Verweise`} auf Notizen, die es noch nicht gibt
            </p>
          {/if}
          <div class="mt-3 flex flex-wrap gap-2">
            <a href="/notiz/{gewaehlt.id}" class="inline-flex min-h-11 items-center gap-1.5 rounded-md bg-accent-500 px-3 font-medium text-accent-ink md:min-h-9">
              <Icon name="file-text" size={14} /> Öffnen
            </a>
            {#if tiefe === 0}
              <button type="button" class="inline-flex min-h-11 items-center rounded-md border border-border-stark px-3 md:min-h-9" onclick={() => { tiefe = 2; setTimeout(() => karte?.einpassen(), 0); }}>Nur Umgebung</button>
            {/if}
          </div>
          {#if nachbarn.length}
            <ul class="mt-3 flex max-h-72 flex-col gap-0.5 overflow-y-auto">
              {#each nachbarn as n (n.id)}
                <li>
                  <button
                    type="button"
                    class="flex w-full items-baseline gap-2 rounded-md px-2 py-1.5 text-left hover:bg-surface-2 max-md:min-h-11"
                    onclick={() => waehlen(n.id)}
                  >
                    <span class="min-w-0 flex-1 truncate {n.geist ? 'text-muted italic' : ''}">{n.titel || 'Ohne Titel'}</span>
                    <span class="shrink-0 text-xs text-muted">{WIE[n.wie]}</span>
                  </button>
                </li>
              {/each}
            </ul>
          {/if}
        </section>
      {:else}
        <section class="rounded-lg border border-border p-3 text-muted">
          <p>
            {data.netz.knoten.length === 1 ? '1 Notiz' : `${data.netz.knoten.length} Notizen`},
            {anzahlKanten === 1 ? '1 Verbindung' : `${anzahlKanten} Verbindungen`}.
          </p>
          <p class="mt-2">
            Tippe auf einen Punkt, um die Notiz und ihre Nachbarn zu sehen. Doppelklick öffnet sie.
            „Umgebung“ zeigt dann nur, was in ein oder zwei Schritten erreichbar ist.
          </p>
          {#if anzahlKanten === 0}
            <p class="mt-2">
              Noch ist nichts verbunden. Schreib <code>[[Titel]]</code> in eine Notiz oder verbinde in
              der Liste mehrere über „Auswählen“.
            </p>
          {/if}
        </section>
      {/if}

      <section class="rounded-lg border border-border p-3 text-xs text-muted max-lg:hidden">
        <h2 class="mb-2 font-semibold text-text">Legende</h2>
        <p class="flex items-center gap-2"><svg width="32" height="8" aria-hidden="true"><line x1="0" y1="4" x2="32" y2="4" stroke="currentColor" stroke-width="1.5" /></svg> von Hand verbunden</p>
        <p class="mt-1 flex items-center gap-2"><svg width="32" height="8" aria-hidden="true"><line x1="0" y1="4" x2="28" y2="4" stroke="currentColor" stroke-width="1.5" stroke-dasharray="5 4" /><path d="M26 0 L32 4 L26 8 z" fill="currentColor" /></svg> [[Verweis]] im Text</p>
        <p class="mt-1 flex items-center gap-2"><svg width="32" height="12" aria-hidden="true"><circle cx="16" cy="6" r="4.5" fill="none" stroke="currentColor" stroke-width="1.5" /></svg> ohne Verbindung</p>
        <p class="mt-1 flex items-center gap-2"><svg width="32" height="12" aria-hidden="true"><circle cx="16" cy="6" r="4" fill="none" stroke="currentColor" stroke-width="1.2" stroke-dasharray="2 2" /></svg> fehlt noch (Verweis ohne Notiz)</p>
        <p class="mt-1 flex items-center gap-2"><svg width="32" height="14" aria-hidden="true"><rect x="10" y="1" width="9" height="9" rx="1.5" transform="rotate(45 14.5 5.5)" fill="none" stroke="currentColor" stroke-width="1.5" /></svg> Notizbuch, gepunktet zu seinen Notizen</p>
        <p class="mt-1">Farbe = {faerbung === 'tag' ? 'erstes Schlagwort' : 'Notizbuch'}, Größe = Zahl der Verbindungen. Getrennte Gruppen liegen nebeneinander.</p>
      </section>
    </aside>
  </div>
</div>

<style>
  .netz-flaeche {
    background:
      radial-gradient(circle at 50% 45%, color-mix(in srgb, var(--color-akzent) 7%, transparent), transparent 65%),
      color-mix(in srgb, var(--color-surface) 70%, black);
  }
</style>
