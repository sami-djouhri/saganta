<script lang="ts">
  import { untrack } from 'svelte';
  import { enhance } from '$app/forms';
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { Button, Icon, KATEGORIE_HEX, LeerZustand, eingerueckt, hausfarbe } from '@saganta/ui';
  import Hervorhebung from '#lib/components/Hervorhebung.svelte';
  import { VERBINDEN_HOECHSTENS } from '#lib/sammel.ts';
  import { HAT_BESCHRIFTUNG, HAT_FILTER, OHNE_BUCH, SORTIERUNGEN, umschalten as inListe } from '#lib/filter.ts';
  import { ZEILEN_JE_GRUPPE, alsDatum, gruppieren, standVon, type Gruppe } from '#lib/gruppen.ts';
  import { mitKlartext, passtZuTags, passtZurSuche } from '#lib/sicht/anzeige.ts';
  import { notizVerschluesseln } from '#lib/sicht/krypto.ts';
  import { tresor } from '#lib/sicht/tresor.svelte.ts';
  import type { Notizbuch } from '#lib/types.ts';
  import { zielAdresse } from '#lib/verknuepfungen.ts';
  import { zaehlerAusListe } from '#lib/zaehler.ts';
  import type { ActionData, PageData } from './$types';

  let { data, form }: { data: PageData; form: ActionData } = $props();

  const FARBEN: readonly string[] = KATEGORIE_HEX;

  $effect(() => {
    if (tresor.offen) void tresor.alleOeffnen([...data.notizen, ...data.privatKandidaten].map((n) => n.chiffre));
  });
  let notizen = $derived.by(() => {
    const klar = tresor.klar;
    let liste = data.notizen.map((n) => mitKlartext(n, klar));
    if (data.suche || data.gewaehlteTags.length) {
      const da = new Set(liste.map((n) => n.id));
      const dazu = data.privatKandidaten.filter((n) => {
        const k = n.chiffre ? klar[n.chiffre] : undefined;
        return !da.has(n.id) && k && passtZurSuche(k, data.suche) && passtZuTags(k, data.gewaehlteTags);
      });
      liste = [...liste, ...dazu.map((n) => mitKlartext(n, klar))];
    }
    if (data.sortierung === 'titel') {
      liste = [...liste].sort(
        (a, b) => Number(b.angeheftet) - Number(a.angeheftet) || (a.titel === '' ? 1 : 0) - (b.titel === '' ? 1 : 0) || a.titel.localeCompare(b.titel, 'de'),
      );
    }
    return liste;
  });
  let alleTags = $derived.by(() => {
    const menge = new Set(data.tags);
    for (const n of notizen) if (n.privat) for (const t of n.tags) menge.add(t);
    return [...menge].sort((a, b) => a.localeCompare(b, 'de'));
  });
  let buchGemeinsam = $derived(new Map(data.notizbuecher.map((b) => [String(b.id), Boolean(b.gemeinsam)])));
  // Neue Notiz: in privater Ablage gleich im Browser verschlüsselt, sonst Klartext.
  let neuerTitel = $state('');
  let anlegenFehler = $state('');

  let aktuellesBuch = $derived(data.notizbuecher.find((b) => String(b.id) === data.notizbuch) ?? null);
  let buchBearbeiten = $state(false);

  // Mehrfachauswahl (wie in der App seit 0.3.0). Die Auswahl gilt der
  // angezeigten Liste: wechselt der Filter, fällt heraus, was nicht mehr da ist.
  let auswahlModus = $state(false);
  let auswahl = $state<number[]>([]);
  let sichtbar = $derived(new Set(notizen.map((n) => n.id)));
  let gewaehlt = $derived(auswahl.filter((id) => sichtbar.has(id)));
  function umschalten(id: number) {
    auswahl = auswahl.includes(id) ? auswahl.filter((x) => x !== id) : [...auswahl, id];
  }
  function auswahlBeenden() {
    auswahlModus = false;
    auswahl = [];
  }

  // Die Wörter der laufenden Suche, für die Markierung in den Treffern.
  let suchbegriffe = $derived((data.suche ?? '').split(/\s+/).filter(Boolean));

  // Einmal übernehmen, danach gehört das Feld der Tastatur (siehe untrack).
  let sucheFeld = $state(untrack(() => data.suche ?? ''));
  let neuesBuch = $state('');
  let buchFormOffen = $state(false);

  // Die Suche läuft über die Adresse, nicht über einen lokalen Zustand: so ist
  // ein Suchergebnis teilbar, im Verlauf auffindbar und übersteht das Neuladen.
  let entprellung: ReturnType<typeof setTimeout> | undefined;
  function suchen(wert: string) {
    clearTimeout(entprellung);
    entprellung = setTimeout(() => {
      const ziel = new URL(page.url.href);
      if (wert.trim()) ziel.searchParams.set('q', wert.trim());
      else ziel.searchParams.delete('q');
      goto(`${ziel.pathname}${ziel.search}`, { reset: false });
    }, 250);
  }

  // Irgendein Filter außer der Suche gesetzt? Dann gibt es „Filter zurücksetzen“.
  let filterAktiv = $derived(
    Boolean(data.notizbuch || data.gewaehlteTags.length || data.hat.length || data.sortierung || data.projekt || data.archivierte),
  );
  function ohneFilter(): string {
    const ziel = new URL(page.url.href);
    for (const feld of ['buch', 'tag', 'hat', 'sort', 'projekt', 'nur', 'archiv', 'offen', 'heute']) ziel.searchParams.delete(feld);
    return `${ziel.pathname}${ziel.search}` || '/';
  }
  function sortieren(wert: string) {
    goto(filterAdresse('sort', wert || null), { reset: false });
  }

  function filterAdresse(feld: string, wert: string | null): string {
    const ziel = new URL(page.url.href);
    if (wert === null) ziel.searchParams.delete(feld);
    else ziel.searchParams.set(feld, wert);
    return `${ziel.pathname}${ziel.search}` || '/';
  }

  // Projektfilter: ein anderes Projekt setzt „nur dieses" zurueck, sonst
  // stuende der Schalter an einem Projekt, fuer das er nie gewaehlt wurde.
  function projektWaehlen(wert: string) {
    const ziel = new URL(page.url.href);
    if (wert) ziel.searchParams.set('projekt', wert);
    else ziel.searchParams.delete('projekt');
    ziel.searchParams.delete('nur');
    goto(`${ziel.pathname}${ziel.search}`, { reset: false });
  }

  let gruppiert = $derived(!data.suche && !data.sortierung);
  let nurOffen = $derived(data.nurOffen);
  let nurHeute = $derived(data.nurHeute);
  // Am Handy stehen Tags, Hat und Sortierung hinter einem Knopf, sonst begann
  // die Liste erst nach rund 700 px.
  let filterOffen = $state(false);
  const istHeute = (n: { geaendert_am: string }) => alsDatum(n.geaendert_am).toDateString() === new Date().toDateString();
  // Beim Projektfilter schneidet die Seite selbst, Offen und Heute dann über
  // die geladenen Notizen (der Dienst kennt den Teilbaum nicht).
  let angezeigt = $derived(
    data.projekt
      ? notizen.filter((n) => (!nurOffen || (n.aufgaben_offen ?? 0) > 0) && (!nurHeute || istHeute(n)))
      : notizen,
  );
  let gruppen = $derived(
    gruppiert
      ? gruppieren(angezeigt)
      : [{ schluessel: 'treffer', titel: data.suche ? 'Treffer' : 'Notizen', notizen: angezeigt, offen: true }],
  );
  // Vom Nutzer auf- oder zugeklappt, je Gruppe; sonst gilt die Vorgabe der Gruppe.
  let aufgeklappt = $state<Record<string, boolean>>({});
  let ganz = $state<Record<string, boolean>>({});
  const istOffen = (g: Gruppe) => aufgeklappt[g.schluessel] ?? g.offen;

  // Vom Dienst über den ganzen Bestand; ohne Antwort oder beim Projektfilter die geladenen.
  let zaehler = $derived(data.zaehler ?? zaehlerAusListe(notizen, istHeute));

  // Ring je Notizbuch: Anteil erledigter Aufgaben im ganzen Buch. Den Stand
  // liefert der Dienst mit der Notizbuch-Liste, damit er auch stimmt, wenn nur
  // ein Buch geladen ist (vorher fielen dann alle anderen Ringe auf leer).
  function buchRing(buch: Notizbuch): string {
    const offen = buch.aufgaben_offen ?? 0;
    const erledigt = buch.aufgaben_erledigt ?? 0;
    if (offen + erledigt === 0) return '0%';
    return `${Math.round((erledigt / (offen + erledigt)) * 100)}%`;
  }
  let buchName = $derived(new Map(data.notizbuecher.map((b) => [b.id, b.name])));

  function wann(roh: string): string {
    const d = alsDatum(roh);
    if (Number.isNaN(d.getTime())) return '';
    const min = Math.round((Date.now() - d.getTime()) / 60000);
    if (min < 1) return 'jetzt';
    if (min < 60) return `${min}m`;
    if (min < 24 * 60 && d.toDateString() === new Date().toDateString()) return `${Math.round(min / 60)}h`;
    if (min < 7 * 24 * 60) return d.toLocaleDateString('de-DE', { weekday: 'short' }).replace('.', '');
    return d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' });
  }
</script>

<div class="flex flex-col gap-6">
  <header class="flex flex-wrap items-center justify-between gap-3">
    <h1 class="font-display text-3xl">Notizen</h1>
    <form
      method="POST"
      action="?/anlegen"
      use:enhance={async ({ formData, cancel }) => {
        anlegenFehler = '';
        const privatAblage = tresor.eingerichtet && !(data.notizbuch && buchGemeinsam.get(data.notizbuch));
        if (privatAblage && tresor.aktiv) {
          const klar = { titel: neuerTitel.trim(), inhalt: '', tags: [] };
          const chiffre = await notizVerschluesseln(klar, tresor.aktiv);
          tresor.klar[chiffre] = klar;
          formData.delete('titel');
          formData.set('chiffre', chiffre);
        } else if (privatAblage) {
          anlegenFehler = 'Private Notizen sind gesperrt. Erst entsperren, dann anlegen.';
          cancel();
        }
      }}
      class="flex w-full items-center gap-2 sm:w-auto"
    >
      {#if data.notizbuch}
        <input type="hidden" name="notizbuch_id" value={data.notizbuch} />
      {/if}
      <input
        name="titel"
        bind:value={neuerTitel}
        placeholder="Titel der neuen Notiz"
        class="min-w-0 flex-1 rounded-md border border-border-stark bg-surface px-3 py-2 text-base max-md:min-h-11 sm:w-56 sm:flex-none sm:text-sm"
      />
      <Button type="submit" size="sm">
        <Icon name="plus" size={16} /> Neue Notiz
      </Button>
    </form>
  </header>
  {#if anlegenFehler}<p class="text-sm text-fehler" role="alert">{anlegenFehler}</p>{/if}

  <!-- Abfragezeile: Suche plus die gesetzten Filter als Bausteine zum Wegklicken. -->
  <div class="konsole-feld flex flex-wrap items-center gap-2 px-3 py-2">
    <span class="font-mono text-sm text-akzent" aria-hidden="true">❯</span>
    {#if aktuellesBuch}
      <a href={filterAdresse('buch', null)} class="rounded-md bg-accent-500/15 px-2 py-0.5 font-mono text-xs text-akzent-stark" title="Filter entfernen">buch:{aktuellesBuch.name} ×</a>
      {#if aktuellesBuch.projekt}
        <!-- Notizbuch je Projekt (seit 29.11.): zurück zur Projektakte. -->
        <a href={zielAdresse('projekt', aktuellesBuch.projekt, page.url.host)} class="rounded-md border border-border px-2 py-0.5 text-xs text-muted hover:text-text">Projekt öffnen</a>
      {/if}
    {:else if data.notizbuch === OHNE_BUCH}
      <a href={filterAdresse('buch', null)} class="rounded-md bg-accent-500/15 px-2 py-0.5 font-mono text-xs text-akzent-stark" title="Filter entfernen">ohne buch ×</a>
    {/if}
    {#each data.gewaehlteTags as tag (tag)}
      <a href={filterAdresse('tag', inListe(data.gewaehlteTags, tag))} class="rounded-md bg-accent-500/15 px-2 py-0.5 font-mono text-xs text-akzent-stark" title="Filter entfernen">#{tag} ×</a>
    {/each}
    {#each data.hat as h (h)}
      <a href={filterAdresse('hat', inListe(data.hat, h))} class="rounded-md bg-accent-500/15 px-2 py-0.5 font-mono text-xs text-akzent-stark" title="Filter entfernen">hat:{HAT_BESCHRIFTUNG[h].toLowerCase()} ×</a>
    {/each}
    <input
      bind:value={sucheFeld}
      oninput={() => suchen(sucheFeld)}
      placeholder="Suchen in Titel, Text und Tags"
      class="min-w-32 flex-1 bg-transparent py-1 font-mono text-base outline-none placeholder:text-muted max-md:min-h-11 sm:text-sm"
      aria-label="Notizen durchsuchen"
    />
    <span class="font-mono text-xs text-muted">{angezeigt.length}</span>
  </div>

  <!-- Zähler-Leiste: alle vier zählt und filtert der Dienst (seit 2026-12-08). -->
  <div class="grid grid-cols-4 gap-2 font-mono text-xs uppercase tracking-wide">
    <a
      href={ohneFilter()}
      class="rounded-lg bg-surface-2 px-2 py-2 text-center {!filterAktiv && !nurOffen && !nurHeute ? 'text-akzent ring-1 ring-akzent' : 'text-muted'}"
    >
      <b class="block text-base normal-case tracking-normal {!filterAktiv && !nurOffen && !nurHeute ? 'text-akzent-stark' : 'text-text'}">{zaehler.alle}</b>Alle
    </a>
    <a href={filterAdresse('offen', nurOffen ? null : '1')} aria-current={nurOffen ? 'true' : undefined} title={zaehler.offen === null ? 'Aufgaben-Dienst antwortet nicht' : undefined} class="rounded-lg bg-surface-2 px-2 py-2 text-center {nurOffen ? 'text-akzent ring-1 ring-akzent' : 'text-muted'}">
      <b class="block text-base normal-case tracking-normal {nurOffen ? 'text-akzent-stark' : 'text-text'}">{zaehler.offen ?? '–'}</b>Offen
    </a>
    <a href={filterAdresse('hat', inListe(data.hat, 'angeheftet'))} class="rounded-lg bg-surface-2 px-2 py-2 text-center {data.hat.includes('angeheftet') ? 'text-akzent ring-1 ring-akzent' : 'text-muted'}">
      <b class="block text-base normal-case tracking-normal {data.hat.includes('angeheftet') ? 'text-akzent-stark' : 'text-text'}">{zaehler.angeheftet}</b><span class="max-sm:hidden">Angeheftet</span><span class="sm:hidden">Angeh.</span>
    </a>
    <a href={filterAdresse('heute', nurHeute ? null : '1')} aria-current={nurHeute ? 'true' : undefined} class="rounded-lg bg-surface-2 px-2 py-2 text-center {nurHeute ? 'text-akzent ring-1 ring-akzent' : 'text-muted'}">
      <b class="block text-base normal-case tracking-normal {nurHeute ? 'text-akzent-stark' : 'text-text'}">{zaehler.heute ?? '–'}</b>Heute
    </a>
  </div>

  <div class="flex flex-col gap-6 lg:flex-row">
    <!-- Notizbücher und Tags -->
    <aside class="w-full shrink-0 lg:w-56">
      <div class="flex items-center justify-between">
        <h2 class="text-xs font-semibold uppercase tracking-wide text-muted">Notizbücher</h2>
        <button
          type="button"
          class="grid size-11 place-items-center rounded-md text-muted hover:bg-surface-2 hover:text-text lg:size-9"
          onclick={() => (buchFormOffen = !buchFormOffen)}
          aria-label="Notizbuch anlegen"
          title="Notizbuch anlegen"
        >
          <Icon name="plus" size={14} />
        </button>
      </div>

      {#if buchFormOffen}
        <form
          method="POST"
          action="?/notizbuchAnlegen"
          use:enhance={() =>
            ({ update }) => {
              neuesBuch = '';
              buchFormOffen = false;
              return update();
            }}
          class="mt-2 flex gap-1"
        >
          <input
            name="name"
            bind:value={neuesBuch}
            placeholder="Name"
            class="min-w-0 flex-1 rounded-md border border-border-stark bg-surface px-2 py-1 text-sm"
          />
          <Button type="submit" size="sm" variant="ghost">OK</Button>
        </form>
      {/if}

      <!-- Am Handy EINE waagerecht wischbare Zeile Chips statt einer Liste:
           als umbrechende Chips standen die Notizbuecher in drei Zeilen, und die
           erste Notiz begann erst bei rund 620 px (gemessen 2026-11-14). -->
      <nav class="-mx-1 mt-2 flex gap-1.5 overflow-x-auto px-1 pb-1 text-sm lg:mx-0 lg:flex-col lg:gap-0.5 lg:overflow-visible lg:px-0 lg:pb-0">
        <a
          href={filterAdresse('buch', null)}
          class="flex shrink-0 items-center rounded-full border border-border-stark px-3 py-1.5 max-lg:min-h-11 lg:rounded-md lg:border-0 lg:px-2 {!data.notizbuch
            ? 'bg-surface-2 text-text'
            : 'text-muted hover:text-text'}">Alle</a
        >
        <a
          href={filterAdresse('buch', data.notizbuch === OHNE_BUCH ? null : OHNE_BUCH)}
          class="flex shrink-0 items-center rounded-full border border-border-stark px-3 py-1.5 max-lg:min-h-11 lg:rounded-md lg:border-0 lg:px-2 {data.notizbuch === OHNE_BUCH
            ? 'bg-surface-2 text-text'
            : 'text-muted hover:text-text'}">Ohne Notizbuch</a
        >
        {#each data.notizbuecher as buch (buch.id)}
          <div class="group flex shrink-0 items-center gap-1 lg:shrink">
            <a
              href={filterAdresse('buch', String(buch.id))}
              class="min-w-0 flex-1 truncate rounded-full border border-border-stark px-3 py-1.5 max-lg:flex max-lg:min-h-11 max-lg:items-center lg:rounded-md lg:border-0 lg:px-2 {data.notizbuch ===
              String(buch.id)
                ? 'bg-surface-2 text-text'
                : 'text-muted hover:text-text'}"
            >
              <span class="ring-stand mr-1.5 inline-block align-middle" style="--gr: 0.9rem; --p: {buchRing(buch)}" aria-hidden="true"></span>{buch.name}
              {#if buch.gemeinsam}<span class="ml-1 font-mono text-[0.75rem] uppercase tracking-wider text-akzent" title="Gemeinsam: Notizen darin dürfen im Klartext liegen">gemeinsam</span>{/if}
              <span class="ml-1 text-xs text-muted">{buch.anzahl_notizen}</span>
            </a>
            <form
              method="POST"
              action="?/notizbuchLoeschen"
              use:enhance
              class="hidden transition-opacity lg:block lg:opacity-0 lg:group-hover:opacity-100 lg:group-focus-within:opacity-100"
            >
              <input type="hidden" name="id" value={buch.id} />
              <button
                type="submit"
                class="grid size-6 place-items-center rounded text-muted hover:text-text"
                aria-label="Notizbuch {buch.name} entfernen"
                title="Entfernen, die Notizen darin bleiben"
              >
                <Icon name="x" size={14} />
              </button>
            </form>
          </div>
        {/each}
      </nav>

      {#if aktuellesBuch}
        {#if buchBearbeiten}
          <form
            method="POST"
            action="?/notizbuchAendern"
            use:enhance={() =>
              ({ result, update }) => {
                if (result.type === 'success') buchBearbeiten = false;
                return update();
              }}
            class="mt-3 flex flex-col gap-2 rounded-md border border-border p-3"
          >
            <input type="hidden" name="id" value={aktuellesBuch.id} />
            <input type="hidden" name="sortierung" value={aktuellesBuch.sortierung} />
            <label class="text-xs text-muted" for="buch-name">Name</label>
            <input
              id="buch-name"
              name="name"
              value={aktuellesBuch.name}
              class="rounded-md border border-border-stark bg-surface px-2 py-1 text-sm"
            />
            <fieldset class="flex flex-wrap gap-2">
              <legend class="mb-1 text-xs text-muted">Farbe</legend>
              {#each FARBEN as f (f)}
                <label class="cursor-pointer" title={f}>
                  <input
                    type="radio"
                    name="farbe"
                    value={f}
                    checked={hausfarbe(aktuellesBuch.farbe ?? KATEGORIE_HEX[0]).toUpperCase() === f}
                    class="peer sr-only"
                  />
                  <span
                    class="block size-6 rounded-full ring-offset-2 ring-offset-surface peer-checked:ring-2 peer-checked:ring-text peer-focus-visible:ring-2 peer-focus-visible:ring-akzent"
                    style="background-color: {f}"
                  ></span>
                </label>
              {/each}
            </fieldset>
            {#if tresor.eingerichtet}
              <label class="flex items-start gap-2 text-xs">
                <input type="hidden" name="gemeinsam" value={aktuellesBuch.gemeinsam ? 'true' : 'false'} />
                <input
                  type="checkbox"
                  checked={aktuellesBuch.gemeinsam}
                  onchange={(e) => {
                    const versteckt = e.currentTarget.previousElementSibling as HTMLInputElement;
                    versteckt.value = e.currentTarget.checked ? 'true' : 'false';
                  }}
                />
                <span>
                  <b class="block">Gemeinsam</b>
                  <span class="text-muted">Neue Notizen darin bleiben im Klartext, etwa damit Helfer sie lesen können. Ausgeschaltet werden alle Notizen darin privat.</span>
                </span>
              </label>
            {/if}
            <div class="flex gap-2">
              <Button type="submit" size="sm">Speichern</Button>
              <Button type="button" size="sm" variant="ghost" onclick={() => (buchBearbeiten = false)}>
                Abbrechen
              </Button>
            </div>
          </form>
          <!-- Entfernen auch am Handy: das kleine x in der Liste gibt es nur am
               PC (Hover), unter lg fehlte der Weg ganz. -->
          <form method="POST" action="?/notizbuchLoeschen" use:enhance class="mt-2">
            <input type="hidden" name="id" value={aktuellesBuch.id} />
            <Button type="submit" size="sm" variant="danger" title="Die Notizen darin bleiben">
              <Icon name="trash" size={14} /> Notizbuch entfernen
            </Button>
          </form>
        {:else}
          <button
            type="button"
            class="mt-2 flex min-h-11 items-center gap-2 text-sm text-muted hover:text-text lg:min-h-9"
            onclick={() => (buchBearbeiten = true)}
          >
            <Icon name="pen" size={14} /> „{aktuellesBuch.name}" bearbeiten
          </button>
        {/if}
      {/if}

      {#if data.projekte.length}
        <h2 class="mt-4 text-xs font-semibold uppercase tracking-wide text-muted lg:mt-6">Projekt</h2>
        <select
          aria-label="Nach Projekt filtern"
          value={data.projekt}
          onchange={(e) => projektWaehlen(e.currentTarget.value)}
          class="mt-2 min-h-11 w-full rounded-md border border-border-stark bg-surface-2 px-2 text-sm outline-none focus:border-accent-500 lg:min-h-9"
        >
          <option value="">Alle Projekte</option>
          {#each data.projekte as z (z.schluessel)}
            <option value={z.slug} selected={z.erstes && z.slug === data.projekt}>{eingerueckt(z)}</option>
          {/each}
        </select>
        {#if data.projekt && (data.unterprojekte > 0 || data.nurDieses)}
          <a
            href={filterAdresse('nur', data.nurDieses ? null : '1')}
            aria-current={data.nurDieses ? "true" : undefined}
            class="mt-2 flex min-h-11 items-center gap-2 rounded-md border px-3 text-sm lg:min-h-9 {data.nurDieses
              ? 'border-accent-500 bg-accent-500/10 text-akzent'
              : 'border-border-stark text-muted hover:text-text'}"
          >
            <Icon name="folder" size={14} /> Nur dieses Projekt
          </a>
          {#if !data.nurDieses}
            <p class="mt-1 text-xs text-muted">
              Mit {data.unterprojekte === 1 ? 'einem Unterprojekt' : `${data.unterprojekte} Unterprojekten`}.
            </p>
          {/if}
        {/if}
      {/if}

      <button
        type="button"
        class="mt-3 flex min-h-11 items-center gap-2 font-mono text-xs uppercase tracking-wider text-akzent lg:hidden"
        aria-expanded={filterOffen}
        onclick={() => (filterOffen = !filterOffen)}
      >
        <Icon name="filter" size={14} /> Filter und Sortierung {filterOffen ? '▾' : '▸'}
      </button>
      <div class={filterOffen ? '' : 'max-lg:hidden'}>
      {#if alleTags.length}
        <h2 class="mt-4 text-xs font-semibold uppercase tracking-wide text-muted lg:mt-6">
          Tags{#if data.gewaehlteTags.length > 1}<span class="ml-1 normal-case tracking-normal">· alle gewählten</span>{/if}
        </h2>
        <div class="-mx-1 mt-2 flex gap-1 overflow-x-auto px-1 pb-1 lg:mx-0 lg:flex-wrap lg:overflow-visible lg:px-0">
          {#each alleTags as tag (tag)}
            <a
              href={filterAdresse('tag', inListe(data.gewaehlteTags, tag))}
              aria-current={data.gewaehlteTags.includes(tag) ? "true" : undefined}
              class="flex shrink-0 items-center rounded-full border px-2 py-0.5 text-xs max-lg:min-h-11 max-lg:px-3 {data.gewaehlteTags.includes(tag)
                ? 'border-accent-500 bg-accent-500/10 text-akzent'
                : 'border-border-stark text-muted hover:text-text'}">{tag}</a
            >
          {/each}
        </div>
      {/if}

      <h2 class="mt-4 text-xs font-semibold uppercase tracking-wide text-muted lg:mt-6">Hat</h2>
      <div class="-mx-1 mt-2 flex gap-1 overflow-x-auto px-1 pb-1 lg:mx-0 lg:flex-wrap lg:overflow-visible lg:px-0">
        {#each HAT_FILTER as h (h)}
          <a
            href={filterAdresse('hat', inListe(data.hat, h))}
            aria-current={data.hat.includes(h) ? "true" : undefined}
            class="flex shrink-0 items-center rounded-full border px-2 py-0.5 text-xs max-lg:min-h-11 max-lg:px-3 {data.hat.includes(h)
              ? 'border-accent-500 bg-accent-500/10 text-akzent'
              : 'border-border-stark text-muted hover:text-text'}">{HAT_BESCHRIFTUNG[h]}</a
          >
        {/each}
      </div>

      <h2 class="mt-4 text-xs font-semibold uppercase tracking-wide text-muted lg:mt-6">Sortierung</h2>
      <select
        aria-label="Sortierung"
        value={data.sortierung}
        onchange={(e) => sortieren(e.currentTarget.value)}
        class="mt-2 min-h-11 w-full rounded-md border border-border-stark bg-surface-2 px-2 text-sm outline-none focus:border-accent-500 lg:min-h-9"
      >
        {#each SORTIERUNGEN as o (o.wert)}
          <option value={o.wert}>{o.name}</option>
        {/each}
      </select>
      {#if data.suche && !data.sortierung}
        <p class="mt-1 text-xs text-muted">Bei einer Suche zuerst die besten Treffer.</p>
      {/if}
      </div>

      {#if filterAktiv}
        <a href={ohneFilter()} class="mt-4 flex min-h-11 items-center gap-2 text-sm text-akzent hover:underline lg:min-h-9">
          <Icon name="x" size={14} /> Filter zurücksetzen
        </a>
      {/if}

      <a
        href={filterAdresse('archiv', data.archivierte ? null : '1')}
        class="mt-4 flex min-h-11 items-center gap-2 text-sm lg:mt-6 lg:min-h-9 {data.archivierte
          ? 'text-text'
          : 'text-muted hover:text-text'}"
      >
        <Icon name="archive" size={14} />
        {data.archivierte ? 'Archiv verlassen' : 'Archiv zeigen'}
      </a>
    </aside>

    <!-- Notizen -->
    <section class="min-w-0 flex-1">
      {#if form && 'fehler' in form}
        <p class="mb-3 rounded-md border border-fehler/60 bg-fehler/10 px-3 py-2 text-sm text-fehler">
          {form.fehler}
        </p>
      {/if}
      {#if form && 'sammelMeldung' in form}
        <p class="mb-3 rounded-md border border-border bg-surface-2/40 px-3 py-2 text-sm" role="status">
          {form.sammelMeldung}
          {#if 'papierkorb' in form && form.papierkorb}<a href="/papierkorb" class="ml-1 underline">Zum Papierkorb</a>{/if}
        </p>
      {/if}

      {#if notizen.length}
        <div class="mb-3 flex flex-wrap items-center gap-2">
          {#if !auswahlModus}
            <Button type="button" size="sm" variant="ghost" onclick={() => (auswahlModus = true)}>
              <Icon name="check" size={14} /> Auswählen
            </Button>
          {:else}
            <form
              method="POST"
              action="?/sammel"
              use:enhance={({ submitter, cancel }) => {
                if (
                  submitter?.getAttribute('value') === 'loeschen' &&
                  !confirm(`${gewaehlt.length === 1 ? '1 Notiz' : `${gewaehlt.length} Notizen`} in den Papierkorb legen?`)
                ) {
                  cancel();
                  return;
                }
                return async ({ result, update }) => {
                  if (result.type === 'success') auswahlBeenden();
                  await update();
                };
              }}
              class="flex flex-wrap items-center gap-2 rounded-md border border-border bg-surface-2/40 px-3 py-2"
            >
              {#each gewaehlt as id (id)}<input type="hidden" name="id" value={id} />{/each}
              <span class="text-sm">{gewaehlt.length} gewählt</span>
              <button
                type="button"
                class="min-h-11 px-2 text-xs text-muted underline hover:text-text md:min-h-0"
                onclick={() =>
                  (auswahl = gewaehlt.length === notizen.length ? [] : notizen.map((n) => n.id))}
              >
                {gewaehlt.length === notizen.length ? 'keine' : 'alle'}
              </button>
              {#if gewaehlt.length}
                {#if gewaehlt.length >= 2}
                  <!-- Eigene Aktion: verbindet jede gewählte Notiz mit jeder anderen. -->
                  <Button
                    type="submit"
                    formaction="?/verbinden"
                    size="sm"
                    variant="ghost"
                    disabled={gewaehlt.length > VERBINDEN_HOECHSTENS}
                    title={gewaehlt.length > VERBINDEN_HOECHSTENS
                      ? `Höchstens ${VERBINDEN_HOECHSTENS} auf einmal`
                      : 'Jede gewählte Notiz mit jeder anderen verbinden'}
                  >
                    <Icon name="link" size={14} /> Verbinden
                  </Button>
                {/if}
                <Button type="submit" name="aktion" value="anheften" size="sm" variant="ghost">Anheften</Button>
                <Button type="submit" name="aktion" value="loesen" size="sm" variant="ghost">Lösen</Button>
                <Button
                  type="submit"
                  name="aktion"
                  value={data.archivierte ? 'zurueckholen' : 'archivieren'}
                  size="sm"
                  variant="ghost">{data.archivierte ? 'Aus dem Archiv' : 'Archivieren'}</Button
                >
                <select
                  name="buch"
                  aria-label="Ziel-Notizbuch"
                  class="rounded-md border border-border-stark bg-surface px-2 py-1 text-sm max-md:min-h-11"
                >
                  <option value="">ohne Notizbuch</option>
                  {#each data.notizbuecher as b (b.id)}<option value={b.id}>{b.name}</option>{/each}
                </select>
                <Button type="submit" name="aktion" value="verschieben" size="sm" variant="ghost">Verschieben</Button>
                <Button type="submit" name="aktion" value="loeschen" size="sm" variant="ghost">
                  <Icon name="trash" size={14} /> Löschen
                </Button>
              {/if}
              <Button type="button" size="sm" variant="ghost" onclick={auswahlBeenden}>Fertig</Button>
            </form>
          {/if}
        </div>
      {/if}

      {#if angezeigt.length === 0}
        {#if nurOffen}
          <LeerZustand text="Keine Notiz mit offener Aufgabe." icon="square-check" knopf={{ label: 'Alle zeigen', href: filterAdresse('offen', null) }} />
        {:else if nurHeute}
          <LeerZustand text="Heute wurde keine Notiz geändert." icon="clock" knopf={{ label: 'Alle zeigen', href: filterAdresse('heute', null) }} />
        {:else if data.suche}
          <LeerZustand text={`Keine Notiz enthält „${data.suche}".`} icon="search" knopf={{ label: 'Suche zurücksetzen', href: filterAdresse('q', null) }} />
        {:else if data.projekt}
          <LeerZustand
            text={`Keine Notiz an „${data.projektName}"${data.nurDieses ? '' : ' oder seinen Unterprojekten'}.`}
            icon="folder"
            knopf={{ label: 'Alle Notizen', href: filterAdresse('projekt', null) }}
          />
        {:else if data.archivierte}
          <LeerZustand text="Nichts im Archiv." icon="archive" knopf={{ label: 'Alle Notizen', href: filterAdresse('archiv', null) }} />
        {:else if data.notizbuch || data.gewaehlteTags.length || data.hat.length}
          <LeerZustand text="Keine Notiz passt zu den Filtern." icon="filter" knopf={{ label: 'Filter zurücksetzen', href: ohneFilter() }} />
        {:else}
          <LeerZustand text="Noch keine Notiz, Titel oben eintippen und anlegen." icon="file-text" />
        {/if}
      {:else}
        <div class="flex flex-col gap-1">
          {#each gruppen as g (g.schluessel)}
            {const auf = $derived(istOffen(g))}
            {const zeilen = $derived(ganz[g.schluessel] ? g.notizen : g.notizen.slice(0, ZEILEN_JE_GRUPPE))}
            <button
              type="button"
              class="band mt-3 first:mt-0 {g.schluessel === 'angeheftet' ? 'leuchtend' : ''}"
              aria-expanded={auf}
              onclick={() => (aufgeklappt = { ...aufgeklappt, [g.schluessel]: !auf })}
            >
              <span>{g.titel}</span><span class="zahl">{g.notizen.length} {auf ? '▾' : '▸'}</span>
            </button>
            {#if auf}
              <ul class="flex flex-col">
                {#each zeilen as notiz (notiz.id)}
                  {const stand = $derived(standVon(notiz))}
                  <li>
                    <a
                      href="/notiz/{notiz.id}"
                      onclick={(e) => {
                        if (!auswahlModus) return;
                        e.preventDefault();
                        umschalten(notiz.id);
                      }}
                      aria-pressed={auswahlModus ? gewaehlt.includes(notiz.id) : undefined}
                      class="flex items-center gap-3 rounded-xl px-3 py-2.5 transition-colors hover:bg-surface-2 {auswahlModus && gewaehlt.includes(notiz.id) ? 'zeile-gewaehlt' : ''}"
                    >
                      {#if auswahlModus}
                        <span
                          class="grid size-5 shrink-0 place-items-center rounded-md border {gewaehlt.includes(notiz.id) ? 'border-akzent bg-akzent text-surface' : 'border-border-stark'}"
                          aria-hidden="true"
                        >
                          {#if gewaehlt.includes(notiz.id)}<Icon name="check" size={12} />{/if}
                        </span>
                      {:else if stand?.voll}
                        <span class="grid size-6 shrink-0 place-items-center rounded-full bg-erfolg text-[0.75rem] font-bold text-surface shadow-[0_0_10px_rgb(124_240_168/0.5)]" title="Alle {stand.erledigt} Aufgaben erledigt">✓</span>
                      {:else if stand}
                        <span class="ring-stand" style="--p: {stand.prozent}%" title="{stand.erledigt} von {stand.offen + stand.erledigt} Aufgaben erledigt"></span>
                      {:else}
                        <span class="grid size-6 shrink-0 place-items-center" aria-hidden="true"><span class="size-1.5 rounded-full bg-muted/60"></span></span>
                      {/if}
                      <span class="min-w-0 flex-1">
                        <span class="block truncate text-sm font-medium {notiz.gesperrt ? 'text-muted italic' : ''}">
                          {#if notiz.privat}<span class="mr-1 text-muted" title={notiz.gesperrt ? 'Privat, gesperrt' : 'Privat: nur im Gerät lesbar'}>🔒</span>{/if}
                          {#if data.suche}
                            <Hervorhebung text={notiz.titel || 'Ohne Titel'} begriffe={suchbegriffe} />
                          {:else}
                            {notiz.titel || 'Ohne Titel'}
                          {/if}
                        </span>
                        <span class="mt-0.5 block truncate font-mono text-xs text-muted">
                          {#if data.suche && notiz.ausschnitt}
                            <Hervorhebung text={notiz.ausschnitt} begriffe={suchbegriffe} />
                          {:else}
                            {[
                              notiz.notizbuch_id !== null ? buchName.get(notiz.notizbuch_id) : null,
                              ...notiz.tags.slice(0, 2).map((t) => `#${t}`),
                              notiz.anzahl_anhaenge ? `📎${notiz.anzahl_anhaenge}` : null,
                              notiz.anzahl_freigaben ? `geteilt ${notiz.anzahl_freigaben}` : null,
                            ]
                              .filter(Boolean)
                              .join(' · ') || notiz.ausschnitt}
                          {/if}
                        </span>
                      </span>
                      <span class="shrink-0 font-mono text-[0.75rem] text-muted">{wann(notiz.geaendert_am)}</span>
                    </a>
                  </li>
                {/each}
              </ul>
              {#if g.notizen.length > ZEILEN_JE_GRUPPE}
                <button type="button" class="mehr-kachel mt-1" onclick={() => (ganz = { ...ganz, [g.schluessel]: !ganz[g.schluessel] })}>
                  {#if ganz[g.schluessel]}
                    <span>Weniger zeigen</span><span class="font-mono font-normal">▴</span>
                  {:else}
                    <span>Alle {g.notizen.length} zeigen</span><span class="font-mono font-normal">+{g.notizen.length - ZEILEN_JE_GRUPPE} →</span>
                  {/if}
                </button>
              {/if}
            {/if}
          {/each}
        </div>
        {#if data.notizen.length >= 500}
          <p class="mt-3 font-mono text-xs text-muted">Die neuesten 500. Ältere findet die Suche oder ein Filter.</p>
        {/if}
      {/if}
    </section>
  </div>
</div>
