<script lang="ts">
  import { enhance } from '$app/forms';
  import { invalidateAll } from '$app/navigation';
  import { browser } from '$app/env';
  import { alsFormular, finden, paarSchluessel, rufnummerVergleichbar, verschiedenLaden, verschiedenMerken, zusammen } from '#lib/dubletten.ts';
  import { verschluesseltSpeichern } from '#lib/sicht/speichern.ts';
  import { lesen, schonDa, schreiben } from '#lib/vcard.ts';
  import type { KontaktSicht } from '#lib/sicht/kontakt.ts';
  import { Button, FehlerZustand, Icon, LeerZustand } from '@saganta/ui';
  import { abstand, anlass, anzeigeName, datumLang, gruppenStil, kuerzel } from '#lib/anzeige.ts';
  import { anstehendAus, ansicht, gruppenAus, sortiert } from '#lib/sicht/kontakt.ts';
  import { tresor } from '#lib/sicht/tresor.svelte.ts';
  import { alleGewaehlt, alleSichtbaren, anzahlText, bereinigen, umschalten } from '#lib/auswahl.ts';
  import type { ActionData, PageData } from './$types';

  let { data, form }: { data: PageData; form: ActionData } = $props();

  let suche = $state('');
  let gruppe = $state('');

  // Verschluesselte Kontakte oeffnet der Browser; Suche, Gruppen und die
  // naechsten 30 Tage entstehen fuer sie erst hier (der Dienst kennt sie nicht).
  $effect(() => {
    if (tresor.offen) void tresor.alleOeffnen(data.kontakte.filter((k) => k.privat).map((k) => k.chiffre));
  });
  const kontakte = $derived(sortiert(data.kontakte.map((k) => ansicht(k, k.chiffre ? tresor.klar[k.chiffre] : null))));
  const gesperrt = $derived(kontakte.filter((k) => k.gesperrt).length);
  function heuteText(): string {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }
  const anstehend = $derived(
    [...data.anstehend, ...anstehendAus(kontakte.filter((k) => k.privat), heuteText())].sort(
      (a, b) => a.in_tagen - b.in_tagen || a.name.localeCompare(b.name),
    ),
  );
  const gruppen = $derived([...new Set([...data.gruppen, ...gruppenAus(kontakte)])].sort((a, b) => a.localeCompare(b)));

  const gefiltert = $derived(
    kontakte.filter((k) => {
      if (gruppe && k.gruppe !== gruppe) return false;
      const s = suche.trim().toLowerCase();
      if (!s) return true;
      return [k.name, k.zusatz, k.gruppe, k.notiz, ...k.telefone.map((t) => t.wert), ...k.emails.map((m) => m.wert), ...k.adressen.map((x) => x.wert), k.telefon, k.email, k.adresse].some((t) =>
        (t ?? '').toLowerCase().includes(s),
      );
    }),
  );

  const fehlermeldung = $derived(
    form && typeof form === 'object' && 'fehler' in form ? String(form.fehler) : null,
  );
  const umzug = $derived(form && typeof form === 'object' && 'umzug' in form ? form.umzug : null);
  const zusammengefuehrt = $derived(
    form && typeof form === 'object' && 'zusammengefuehrt' in form ? String(form.zusammengefuehrt) : null,
  );
  const eingelesen = $derived(form && typeof form === 'object' && 'eingelesen' in form ? form.eingelesen : null);
  const verschoben = $derived(
    form && typeof form === 'object' && 'verschoben' in form ? (form.verschoben as string[]) : null,
  );
  const zurueckgeholt = $derived(
    form && typeof form === 'object' && 'zurueckgeholt' in form ? Number(form.zurueckgeholt) : null,
  );

  // Massenaktion: Auswahl nur im Browser, verschoben wird in einem Zug am Dienst.
  let waehlen = $state(false);
  let auswahl = $state<Set<string>>(new Set());
  const sichtbareIds = $derived(gefiltert.map((k) => k.id));
  const alleSichtbarGewaehlt = $derived(alleGewaehlt(auswahl, sichtbareIds));
  // Was nach dem Neuladen fehlt, faellt aus der Auswahl (sonst zaehlt der Knopf Geister).
  $effect(() => {
    const neu = bereinigen(auswahl, data.kontakte.map((k) => k.id));
    if (neu.size !== auswahl.size) auswahl = neu;
  });
  function waehlenBeenden() {
    waehlen = false;
    auswahl = new Set();
  }

  // Doppelte Kontakte, dieselbe Regel wie in der App (`$lib/dubletten`).
  // Gesperrte bleiben draussen: was der Browser nicht lesen kann, vergleicht er nicht.
  // „Verschiedene Personen“ liegt nur im Browser, wie in der App nur im Gerät.
  let verschieden = $state<Set<string>>(browser ? verschiedenLaden(localStorage) : new Set());
  const paare = $derived(finden(kontakte, verschieden));
  function verschiedenePersonen(a: KontaktSicht, b: KontaktSicht) {
    verschieden = verschiedenMerken(browser ? localStorage : null, paarSchluessel(a.id, b.id));
    meldung = 'Gemerkt: zwei verschiedene Personen.';
  }
  let dublettenOffen = $state(false);
  let arbeitet = $state(false);
  let meldung = $state<string | null>(null);

  /**
   * Ist einer der beiden verschluesselt, fuehrt der Browser zusammen und
   * speichert das Ergebnis verschluesselt (der Dienst kann es nicht lesen).
   * Sind beide offen, macht es der Server (`?/zusammenfuehren`).
   */
  async function verschluesseltZusammen(behalten: KontaktSicht, weg: KontaktSicht) {
    arbeitet = true;
    meldung = null;
    try {
      const { entwurf, termine } = zusammen(behalten, weg);
      await verschluesseltSpeichern(alsFormular(entwurf), behalten, termine);
      const r = await fetch(`/api/kontakte/${encodeURIComponent(weg.id)}`, { method: 'DELETE' });
      if (!r.ok) throw new Error('Der zweite Kontakt liess sich nicht in den Papierkorb legen.');
      meldung = `Zusammengeführt: „${entwurf.name}“.`;
      await invalidateAll();
    } catch (e) {
      meldung = e instanceof Error ? e.message : String(e);
    } finally {
      arbeitet = false;
    }
  }

  function vcardHerunterladen() {
    const text = schreiben(kontakte);
    const url = URL.createObjectURL(new Blob([text], { type: 'text/vcard;charset=utf-8' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'kontakte.vcf';
    a.click();
    URL.revokeObjectURL(url);
  }

  /** Entsperrt liest der Browser selbst ein und speichert verschluesselt; sonst der Server (offen). */
  async function vcardVerschluesseltEinlesen(datei: File) {
    arbeitet = true;
    meldung = null;
    try {
      const neu = lesen(await datei.text());
      if (neu.length === 0) throw new Error('In der Datei steht kein Kontakt.');
      const bekannt = kontakte.filter((k) => !k.gesperrt).map((k) => ({ name: k.name, telefon: k.telefon }));
      let angelegt = 0;
      for (const e of neu) {
        if (schonDa(bekannt, e, rufnummerVergleichbar)) continue;
        await verschluesseltSpeichern(alsFormular(e), null);
        bekannt.push({ name: e.name, telefon: e.telefon });
        angelegt++;
      }
      meldung = `Eingelesen: ${angelegt}, übersprungen: ${neu.length - angelegt}.`;
      await invalidateAll();
    } catch (e) {
      meldung = e instanceof Error ? e.message : String(e);
    } finally {
      arbeitet = false;
    }
  }
</script>

<svelte:head><title>Saganta Kontakte</title></svelte:head>

<div class="space-y-5">
  <header class="flex flex-wrap items-end justify-between gap-3">
    <div>
      <p class="font-mono text-xs uppercase tracking-widest text-muted">Saganta · Kontakte</p>
      <h1 class="font-display text-3xl leading-tight">Kontakte</h1>
    </div>
    <a
      href="/neu"
      class="inline-flex items-center gap-1.5 rounded-md bg-accent-500 px-3 py-1.5 text-sm font-medium text-accent-ink hover:bg-accent-400"
    >
      <Icon name="plus" size={15} /> Neuer Kontakt
    </a>
  </header>

  {#if data.fehler}
    <FehlerZustand ursache="Die Kontakte konnten nicht geladen werden: {data.fehler}" href="/" />
  {/if}

  {#if fehlermeldung}
    <p class="rounded-lg border border-fehler/40 bg-fehler/10 px-3 py-2 text-sm">{fehlermeldung}</p>
  {/if}

  {#if umzug}
    <p class="rounded-lg border border-erfolg/40 bg-erfolg/10 px-3 py-2 text-sm">
      Aus dem Kalender übernommen: {umzug.uebernommen}{umzug.schon_da
        ? `, ${umzug.schon_da} waren schon da`
        : ''}.
    </p>
  {/if}

  {#if zusammengefuehrt}
    <p class="rounded-lg border border-erfolg/40 bg-erfolg/10 px-3 py-2 text-sm">Zusammengeführt: „{zusammengefuehrt}“.</p>
  {/if}

  {#if eingelesen}
    <p class="rounded-lg border border-erfolg/40 bg-erfolg/10 px-3 py-2 text-sm">
      Eingelesen: {eingelesen.angelegt}, übersprungen: {eingelesen.uebersprungen}.
    </p>
  {/if}

  {#if verschoben}
    <form
      method="POST"
      action="?/zurueckholen"
      use:enhance
      class="flex flex-wrap items-center gap-3 rounded-lg border border-erfolg/40 bg-erfolg/10 px-3 py-2 text-sm"
      role="status"
    >
      <span class="flex-1">
        {verschoben.length ? `${anzahlText(verschoben.length)} im Papierkorb, 30 Tage lang zurückholbar.` : 'Nichts verschoben, die Auswahl war schon weg.'}
        <a class="underline" href="/papierkorb">Papierkorb</a>
      </span>
      {#if verschoben.length}
        <input type="hidden" name="ids" value={verschoben.join(',')} />
        <Button type="submit" size="sm" variant="ghost">Rückgängig</Button>
      {/if}
    </form>
  {/if}

  {#if zurueckgeholt !== null}
    <p class="rounded-lg border border-erfolg/40 bg-erfolg/10 px-3 py-2 text-sm" role="status">
      Zurückgeholt: {anzahlText(zurueckgeholt)}.
    </p>
  {/if}

  {#if meldung}
    <p class="rounded-lg border border-border-stark bg-surface-2 px-3 py-2 text-sm" role="status">{meldung}</p>
  {/if}

  {#if !data.kalenderAktuell}
    <form method="POST" action="?/abgleich" use:enhance class="flex flex-wrap items-center gap-3 rounded-lg border border-warnung/40 bg-warnung/10 px-3 py-2 text-sm">
      <span class="flex-1">Der Kalender hat die letzten Geburtstage noch nicht. Das wird alle zehn Minuten nachgeholt.</span>
      <Button type="submit" variant="ghost" size="sm">Jetzt senden</Button>
    </form>
  {/if}

  {#if anstehend.length > 0}
    <section class="rounded-xl border border-border bg-surface-2/50 p-4" aria-labelledby="anstehend">
      <h2 id="anstehend" class="mb-3 flex items-center gap-2 text-sm font-medium text-muted">
        <Icon name="cake" size={15} /> Die nächsten 30 Tage
      </h2>
      <ul class="space-y-1.5">
        {#each anstehend as a (a.kontakt_id + a.art + a.bezeichnung)}
          <li>
            <a href="/k/{a.kontakt_id}" class="flex items-baseline gap-3 rounded-md px-2 py-1 hover:bg-surface-2">
              <span class="w-24 shrink-0 text-sm {a.in_tagen === 0 ? 'font-semibold text-akzent' : 'text-muted'}"
                >{abstand(a.in_tagen)}</span
              >
              <span class="font-medium">{a.name}</span>
              <span class="text-sm text-muted">{anlass(a)} · {datumLang(a.datum).replace(/ \d{4}$/, '')}</span>
            </a>
          </li>
        {/each}
      </ul>
    </section>
  {/if}

  {#if paare.length > 0}
    <section class="rounded-xl border border-warnung/40 bg-warnung/5 p-4" aria-labelledby="doppelt">
      <button
        type="button"
        onclick={() => (dublettenOffen = !dublettenOffen)}
        aria-expanded={dublettenOffen}
        class="flex w-full items-center gap-2 text-left text-sm font-medium"
      >
        <Icon name="users" size={15} />
        <span id="doppelt" class="flex-1">Doppelte Kontakte ({paare.length})</span>
        <Icon name={dublettenOffen ? 'chevron-down' : 'chevron-right'} size={15} />
      </button>
      {#if dublettenOffen}
        <p class="mt-2 text-xs text-muted">
          Gleiche Nummer oder gleiche Mail; gleicher Name allein ist nur eine Frage. Der behaltene gewinnt bei jedem Feld, das er hat; Lücken,
          Jahrestage, Termine und Notizen kommen vom zweiten dazu. Der zweite geht in den Papierkorb.
        </p>
        <ul class="mt-3 space-y-3">
          {#each paare as p (p.a.id + p.b.id)}
            {const verschluesselt = $derived(p.a.privat || p.b.privat)}
            <li class="rounded-lg border border-border bg-surface-2/50 p-3">
              <p class="text-sm"><span class="font-medium">{anzeigeName(p.a)}</span> und <span class="font-medium">{anzeigeName(p.b)}</span>
                <span class="text-muted">· {p.grund}</span></p>
              <div class="mt-2 flex flex-wrap gap-2">
                {#each [{ behalten: p.a, weg: p.b }, { behalten: p.b, weg: p.a }] as { behalten, weg } (behalten.id)}
                  {#if verschluesselt}
                    <Button type="button" size="sm" variant="ghost" disabled={arbeitet}
                      onclick={() => verschluesseltZusammen(behalten, weg)}>„{anzeigeName(behalten)}“ behalten</Button>
                  {:else}
                    <form method="POST" action="?/zusammenfuehren" use:enhance>
                      <input type="hidden" name="behalten" value={behalten.id} />
                      <input type="hidden" name="weg" value={weg.id} />
                      <Button type="submit" size="sm" variant="ghost">„{anzeigeName(behalten)}“ behalten</Button>
                    </form>
                  {/if}
                {/each}
                {#if !p.sicher}
                  <Button type="button" size="sm" variant="ghost" onclick={() => verschiedenePersonen(p.a, p.b)}>Verschiedene Personen</Button>
                {/if}
              </div>
              {#if p.zusatzHilft && p.a.privat && p.b.privat}
                <p class="mt-2 text-xs text-muted">
                  Tipp: ein Zusatz wie „Arbeit“ oder „Nachbarin“ unterscheidet die beiden überall. Eintragen beim Bearbeiten:
                  <a class="underline" href="/k/{p.a.id}#zusatz">{anzeigeName(p.a)}</a>,
                  <a class="underline" href="/k/{p.b.id}#zusatz">{anzeigeName(p.b)}</a>
                </p>
              {/if}
            </li>
          {/each}
        </ul>
      {/if}
    </section>
  {/if}

  {#if kontakte.length === 0 && !data.fehler}
    <div class="flex flex-col items-center">
      <LeerZustand icon="users" text="Noch keine Kontakte, aber die aus dem Kalender lassen sich übernehmen.">
        <form method="POST" action="?/umzug" use:enhance>
          <Button type="submit">Aus dem Kalender übernehmen</Button>
        </form>
      </LeerZustand>
    </div>
  {:else if kontakte.length > 0}
    <div class="flex flex-wrap items-center gap-2">
      <div class="flex min-w-48 flex-1 items-center gap-2 rounded-md border border-border bg-surface-2 px-3 py-1.5">
        <span class="text-muted"><Icon name="search" size={15} /></span>
        <input
          bind:value={suche}
          placeholder="Name, Nummer, Mail, Ort…"
          aria-label="Kontakte durchsuchen"
          class="min-w-0 flex-1 bg-transparent text-sm outline-none"
        />
        {#if suche}
          <button type="button" onclick={() => (suche = '')} class="text-muted hover:text-text" aria-label="Suche leeren">
            <Icon name="x" size={14} />
          </button>
        {/if}
      </div>
      <span class="text-sm text-muted">{gefiltert.length} von {kontakte.length}{gesperrt ? `, ${gesperrt} gesperrt` : ''}</span>
      {#if waehlen}
        <Button type="button" size="sm" variant="ghost" onclick={waehlenBeenden}>Fertig</Button>
      {:else}
        <Button type="button" size="sm" variant="ghost" onclick={() => (waehlen = true)}>
          <Icon name="check" size={14} /> Auswählen
        </Button>
      {/if}
    </div>

    {#if waehlen}
      <div
        class="sticky top-2 z-10 flex flex-wrap items-center gap-2 rounded-lg border border-border-stark bg-surface-2 px-3 py-2 text-sm"
        role="toolbar"
        aria-label="Auswahl"
      >
        <label class="inline-flex cursor-pointer items-center gap-2">
          <input
            type="checkbox"
            checked={alleSichtbarGewaehlt}
            disabled={sichtbareIds.length === 0}
            onchange={() => (auswahl = alleSichtbaren(auswahl, sichtbareIds))}
          />
          Alle {suche || gruppe ? 'gefilterten' : ''} ({sichtbareIds.length})
        </label>
        <span class="mr-auto text-muted" aria-live="polite">{auswahl.size ? `${anzahlText(auswahl.size)} gewählt` : 'Nichts gewählt'}</span>
        <form
          method="POST"
          action="?/inPapierkorb"
          use:enhance={() => async ({ update, result }) => {
            await update();
            if (result.type === 'success') waehlenBeenden();
          }}
        >
          <input type="hidden" name="ids" value={[...auswahl].join(',')} />
          <Button type="submit" size="sm" variant="ghost" disabled={auswahl.size === 0}>
            <Icon name="trash" size={14} /> In den Papierkorb
          </Button>
        </form>
      </div>
    {/if}

    {#if gruppen.length > 0}
      <div class="flex flex-wrap gap-2" role="group" aria-label="Nach Gruppe filtern">
        <button
          type="button"
          onclick={() => (gruppe = '')}
          aria-pressed={gruppe === ''}
          class="rounded-full border px-3 py-1 text-xs {gruppe === '' ? 'border-border-stark bg-surface-2 text-text' : 'border-border text-muted'}"
          >Alle</button
        >
        {#each gruppen as g (g)}
          <button
            type="button"
            onclick={() => (gruppe = gruppe === g ? '' : g)}
            aria-pressed={gruppe === g}
            style={gruppenStil(g)}
            class="rounded-full border px-3 py-1 text-xs {gruppe && gruppe !== g ? 'opacity-50' : ''}">{g}</button
          >
        {/each}
      </div>
    {/if}

    {#if gefiltert.length === 0}
      <LeerZustand
        icon="search"
        text="Kein Kontakt passt dazu."
        knopf={{ label: 'Filter zurücksetzen', onclick: () => { suche = ''; gruppe = ''; } }}
      />
    {:else}
      <ul class="divide-y divide-border rounded-xl border border-border">
        {#each gefiltert as k (k.id)}
          <li>
            {#if waehlen}
              <label class="flex cursor-pointer items-center gap-3 px-4 py-3 hover:bg-surface-2/60 {auswahl.has(k.id) ? 'bg-surface-2/60' : ''}">
                <input type="checkbox" checked={auswahl.has(k.id)} onchange={() => (auswahl = umschalten(auswahl, k.id))} />
                <span class="min-w-0 flex-1">
                  <span class="block truncate font-medium {k.gesperrt ? 'text-muted' : ''}">{anzeigeName(k)}</span>
                  <span class="block truncate text-sm text-muted">{[k.telefon, k.email].filter(Boolean).join(' · ')}</span>
                </span>
                {#if k.gruppe}
                  <span class="hidden rounded-full border px-2 py-0.5 text-xs sm:inline" style={gruppenStil(k.gruppe)}>{k.gruppe}</span>
                {/if}
              </label>
            {:else}
            <a href="/k/{k.id}" class="flex items-center gap-3 px-4 py-3 hover:bg-surface-2/60">
              <span
                class="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border text-xs font-semibold"
                style={k.gruppe ? gruppenStil(k.gruppe) : ''}
                aria-hidden="true">{#if k.gesperrt}<Icon name="lock" size={14} />{:else}{kuerzel(k.name)}{/if}</span
              >
              <span class="min-w-0 flex-1">
                <span class="block truncate font-medium {k.gesperrt ? 'text-muted' : ''}">{anzeigeName(k)}</span>
                <span class="block truncate text-sm text-muted">
                  {[k.telefon, k.email].filter(Boolean).join(' · ') || (k.geburtstag ? `Geburtstag ${datumLang(k.geburtstag)}` : '')}
                </span>
              </span>
              {#if k.gruppe}
                <span class="hidden rounded-full border px-2 py-0.5 text-xs sm:inline" style={gruppenStil(k.gruppe)}>{k.gruppe}</span>
              {/if}
              <Icon name="chevron-right" size={16} />
            </a>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}
  {/if}

  <!-- vCard, wie in der App: zum Umzug von und zu anderen Programmen. -->
  <section class="flex flex-wrap items-center gap-2 border-t border-border pt-4 text-sm" aria-label="vCard">
    <span class="mr-auto text-muted">vCard (für andere Programme)</span>
    {#if kontakte.some((k) => !k.gesperrt)}
      <Button type="button" size="sm" variant="ghost" onclick={vcardHerunterladen}>
        <Icon name="download" size={14} /> Herunterladen
      </Button>
    {/if}
    {#if tresor.offen}
      <label class="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-border-stark px-3 py-1.5 hover:bg-surface-2">
        <Icon name="plus" size={14} /> Einlesen
        <input
          type="file"
          accept=".vcf,text/vcard,text/x-vcard"
          class="sr-only"
          disabled={arbeitet}
          onchange={(e) => {
            const f = (e.currentTarget as HTMLInputElement).files?.[0];
            if (f) void vcardVerschluesseltEinlesen(f);
          }}
        />
      </label>
    {:else}
      <form method="POST" action="?/vcardEinlesen" enctype="multipart/form-data" use:enhance class="inline-flex">
        <label class="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-border-stark px-3 py-1.5 hover:bg-surface-2">
          <Icon name="plus" size={14} /> Einlesen
          <input
            type="file"
            name="datei"
            accept=".vcf,text/vcard,text/x-vcard"
            class="sr-only"
            onchange={(e) => (e.currentTarget as HTMLInputElement).form?.requestSubmit()}
          />
        </label>
      </form>
    {/if}
  </section>
</div>
