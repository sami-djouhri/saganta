<script lang="ts">
  import { enhance } from '$app/forms';
  import { FehlerZustand, Icon, LeerZustand, appUrlById } from '@saganta/ui';
  import { page } from '$app/state';
  import AufgabeZeile from '#lib/components/AufgabeZeile.svelte';
  import AufgabeDialog from '#lib/components/AufgabeDialog.svelte';
  import Tagesplan from '#lib/components/Tagesplan.svelte';
  import SchnellErfassen from '#lib/components/SchnellErfassen.svelte';
  import type { Aufgabe, Planung } from '#lib/aufgaben-bff.ts';
  import { dauer, tagesGruppen, tagesLast } from '#lib/ordnen.ts';
  import { vorratOhneWartendes } from '#lib/warten.ts';
  import { heuteErledigt, heuteTeilen } from '#lib/ueberblick.ts';
  import type { ActionData, PageData } from './$types';

  let { data, form }: { data: PageData; form: ActionData } = $props();

  const heute = $derived(data.heute);
  const gruppen = $derived(tagesGruppen(data.aufgaben, heute));
  // Wartendes verteilt der Planer nicht, also steht es auch nicht im Vorrat (wie App 0.26.0).
  const vorrat = $derived(vorratOhneWartendes(data.aufgaben, heute));
  const projekteNach = $derived(new Map(data.projekte.map((p) => [p.id, p])));
  const listenNach = $derived(new Map(data.listen.map((l) => [l.id, l])));
  const kapazitaet = $derived(data.tagesbild?.capacity ?? null);
  const frei = $derived(data.tagesbild?.free_minutes ?? 0);
  const last = $derived(tagesLast(data.aufgaben, heute));
  // Der Deckel des Planers greift nur mit Check-in und zaehlt schon Geplantes
  // nicht mit; hier steht deshalb die ehrliche Summe gegen die Kapazitaet.
  const deckel = $derived(kapazitaet?.has_checkin ? kapazitaet.cap_minutes : null);
  const ueberplant = $derived(deckel !== null && last.minuten > deckel);
  const liegen = $derived(data.tagesbild?.backlog ?? []);
  const offeneAnzahl = $derived(gruppen.reduce((n, g) => n + g.aufgaben.length, 0));
  // Wie in der App: zuerst, was ueberfaellig ist oder hohe Prioritaet hat, danach der Rest.
  const geteilt = $derived(heuteTeilen(gruppen.flatMap((g) => g.aufgaben), heute));
  const fertig = $derived(heuteErledigt(data.aufgaben, heute));
  const ueberfaellig = $derived(gruppen.find((g) => g.schluessel === 'ueberfaellig')?.aufgaben.length ?? 0);
  const lage = $derived(
    offeneAnzahl === 0 && fertig.length > 0
      ? 'Alles erledigt'
      : offeneAnzahl === 0
        ? 'Nichts offen'
        : ueberfaellig > 0
          ? `${offeneAnzahl} offen · ${ueberfaellig} überfällig`
          : `${offeneAnzahl} offen`,
  );
  const gesamt = $derived(offeneAnzahl + fertig.length);
  // Das eine Ziel, das zaehlt: offene vor erreichten, A vor B.
  const hauptziel = $derived(
    [...data.ziele].sort((a, b) => Number(a.status === 'achieved') - Number(b.status === 'achieved') || a.priority.localeCompare(b.priority))[0] ?? null,
  );

  const notizenBasis = $derived(appUrlById('notizen', page.url.host));
  const kalenderBasis = $derived(appUrlById('calendar', page.url.host));

  // Der Bearbeiten-Dialog. Bewusst ein lokaler Zustand und kein Routenwechsel:
  // eine Aufgabe zu oeffnen soll die Liste nicht verlassen.
  // Gehalten wird die Kennung, gezeigt der frische Stand aus `data`: nach einem
  // Griff im Dialog (Prioritaet, Frist) laedt die Seite neu, und ein
  // festgehaltenes Objekt zeigte den alten Wert, den „Speichern" zurueckschriebe.
  let gewaehlt = $state<Aufgabe | null>(null);
  const bearbeitet = $derived(gewaehlt ? (data.aufgaben.find((a) => a.id === gewaehlt!.id) ?? gewaehlt) : null);
  // Ein Link mit `?aufgabe=<id>` (aus dem ProjectDeck) oeffnet die Aufgabe
  // gleich; je geladener Kennung einmal, damit Schliessen geschlossen bleibt.
  let zuletztGeoeffnet = '';
  $effect(() => {
    const g = data.geoeffnet;
    if (g && g.id !== zuletztGeoeffnet) {
      zuletztGeoeffnet = g.id;
      gewaehlt = g;
    }
  });
  const notizenZu = $derived(bearbeitet ? (data.notizenNach[bearbeitet.id] ?? []) : []);

  const plan = $derived(
    form && typeof form === 'object' && 'plan' in form ? (form.plan as Planung) : null,
  );
  const planFestgelegt = $derived(
    !!(form && typeof form === 'object' && 'festgelegt' in form && form.festgelegt),
  );
  // Der Notiz-Fehler steht getrennt: sonst erscheint „Bitte einen Titel
  // eingeben" aus dem Notiz-Formular oben am Aufgaben-Formular, wo niemand
  // etwas eingegeben hat.
  const notizFehler = $derived(
    form && typeof form === 'object' && 'notizFehler' in form ? String(form.notizFehler) : null,
  );
  const fehlermeldung = $derived(
    form && typeof form === 'object' && 'fehler' in form ? String(form.fehler) : null,
  );

  const STUFE: Record<string, string> = { geladen: 'Geladen', normal: 'Normal', geschont: 'Geschont', erschöpft: 'Erschöpft' };
  const stufe = $derived(kapazitaet?.level ? (STUFE[kapazitaet.level] ?? null) : null);
</script>

<svelte:head><title>Heute · Saganta Aufgaben</title></svelte:head>

<div class="space-y-5 pb-28">
  <!-- Kopf in einer Zeile wie in der App: Ring, Lage, Aufwand. -->
  <header class="flex items-center gap-3">
    <span class="relative grid place-items-center" title="{fertig.length} von {gesamt} erledigt">
      <span class="tagesring" style="--p:{gesamt ? Math.round((fertig.length / gesamt) * 100) : 0}%"></span>
      <span class="absolute font-mono text-[0.75rem] font-bold text-akzent-stark">{fertig.length}/{gesamt}</span>
    </span>
    <h1 class="min-w-0 flex-1 truncate text-lg font-semibold">{lage}</h1>
    {#if last.minuten > 0}
      <span
        class="shrink-0 font-mono text-xs {ueberplant ? 'font-medium text-warnung' : 'text-muted'}"
        title={last.ohneDauer > 0
          ? `${last.ohneDauer} ${last.ohneDauer === 1 ? 'Aufgabe' : 'Aufgaben'} ohne geschätzte Dauer zählen nicht mit`
          : 'Summe der geschätzten Dauer aller Aufgaben für heute'}
        >≈ {dauer(last.minuten)}{deckel !== null ? ` von ${dauer(deckel)}` : ''}{frei > 0 ? ` · ${dauer(frei)} frei` : ''}</span
      >
    {/if}
  </header>

  {#if data.fehler.bff}
    <FehlerZustand ursache="Die Aufgaben sind gerade nicht erreichbar." />
  {/if}

  {#if fehlermeldung}
    <p class="rounded-lg border border-fehler/40 bg-fehler/10 px-3 py-2 text-sm">{fehlermeldung}</p>
  {/if}

  {#if hauptziel}
    <p class="flex items-center gap-3 rounded-lg bg-accent-500/10 px-3 py-2">
      <span class="feldkopf">{hauptziel.status === 'achieved' ? 'Ziel ✓' : 'Ziel'}</span>
      <span class="min-w-0 truncate text-sm {hauptziel.status === 'achieved' ? 'text-muted line-through' : ''}">{hauptziel.title}</span>
    </p>
  {/if}

  <!-- Der Tag selbst -->
  {#if offeneAnzahl === 0 && fertig.length === 0}
    <LeerZustand
      icon="circle-check"
      text={vorrat.length > 0
        ? `Heute steht nichts an, ${vorrat.length} ${vorrat.length === 1 ? 'Aufgabe wartet' : 'Aufgaben warten'} im Vorrat und „Tag planen“ verteilt sie.`
        : 'Heute steht nichts an.'}
    />
  {/if}
  {#each [
    { schluessel: 'zuerst', titel: 'Zuerst', rechts: 'hoch oder überfällig', liste: geteilt.zuerst, warnend: ueberfaellig > 0 },
    { schluessel: 'danach', titel: geteilt.zuerst.length ? 'Danach' : 'Heute', rechts: String(geteilt.danach.length), liste: geteilt.danach, warnend: false },
    { schluessel: 'fertig', titel: 'Heute erledigt', rechts: String(fertig.length), liste: fertig, warnend: false },
  ] as abschnitt (abschnitt.schluessel)}
    {#if abschnitt.liste.length > 0}
      <section class="space-y-1.5">
        <h2 class="flex items-baseline justify-between">
          <span class="feldkopf {abschnitt.warnend ? '!text-fehler' : ''}">{abschnitt.titel}</span>
          <span class="font-mono text-xs text-muted">{abschnitt.rechts}</span>
        </h2>
        <ul class="space-y-1.5">
          {#each abschnitt.liste as a (a.id)}
            <AufgabeZeile
              aufgabe={a}
              {heute}
              projekt={a.project_id ? (projekteNach.get(a.project_id) ?? null) : null}
              liste={a.liste_id ? (listenNach.get(a.liste_id) ?? null) : null}
              notizen={data.notizenNach[a.id] ?? []}
              oeffnen={(x) => (gewaehlt = x)}
            />
          {/each}
        </ul>
      </section>
    {/if}
  {/each}

  {#if liegen.length > 0}
    <section class="rounded-lg border border-warnung/40 bg-warnung/[0.07] p-3">
      <h2 class="flex items-center gap-2 text-sm font-medium text-warnung">
        <Icon name="chevrons-right" size={15} /> Bleibt liegen
      </h2>
      <ul class="mt-1.5 space-y-0.5 text-xs text-warnung/80">
        {#each liegen.slice(0, 3) as b (b.todo_id)}
          <li>{b.title} · {b.defer_count}× verschoben</li>
        {/each}
      </ul>
      <p class="mt-1.5 text-xs text-muted">
        {liegen.length > 3 ? `+${liegen.length - 3} weitere. ` : ''}Heute dranbleiben oder bewusst
        streichen.
      </p>
    </section>
  {/if}

  <Tagesplan {plan} festgelegt={planFestgelegt} {heute} poolGroesse={vorrat.length} kapazitaet={stufe} />

  <!-- Tagesziele: wenige, grobe Absichten. Bewusst getrennt von den Aufgaben,
       weil sie eine andere Frage beantworten („woran erkenne ich heute Abend,
       dass der Tag gut war?"). -->
  <section class="space-y-2 rounded-xl border border-border bg-surface-2/40 p-4">
    <h2 class="flex items-center gap-2 text-sm font-medium">
      <span class="text-muted"><Icon name="target" size={15} /></span> Tagesziele
    </h2>
    {#if data.ziele.length === 0}
      <LeerZustand kompakt text="Keine Ziele für heute." />
    {:else}
      <ul class="space-y-1">
        {#each data.ziele as z (z.id)}
          <li
            class="flex items-center gap-2 rounded-lg border border-border bg-surface-2/60 px-3 py-2"
          >
            <form method="POST" action="?/zielUmschalten" use:enhance class="shrink-0">
              <input type="hidden" name="id" value={z.id} />
              <input type="hidden" name="erreicht" value={z.status === 'achieved' ? '1' : '0'} />
              <button
                type="submit"
                class="relative flex size-5 items-center justify-center rounded border before:absolute before:-inset-3 before:content-[''] {z.status === 'achieved'
                  ? 'border-accent-500/60 text-akzent'
                  : 'border-border text-transparent hover:text-muted'}"
                aria-label={z.status === 'achieved'
                  ? `Ziel „${z.title}“ wieder öffnen`
                  : `Ziel „${z.title}“ erreicht`}><Icon name="check" size={13} /></button
              >
            </form>
            <span
              class="shrink-0 rounded border px-1.5 py-0.5 font-mono text-xs {z.priority === 'A'
                ? 'border-accent-500/60 text-akzent'
                : 'border-border text-muted'}">{z.priority}</span
            >
            <span
              class="min-w-0 flex-1 truncate text-sm {z.status === 'achieved'
                ? 'text-muted line-through'
                : ''}">{z.title}</span
            >
            <form method="POST" action="?/zielLoeschen" use:enhance>
              <input type="hidden" name="id" value={z.id} />
              <button
                type="submit"
                class="relative grid size-6 place-items-center text-muted before:absolute before:-inset-2.5 before:content-[''] hover:text-fehler"
                aria-label="Ziel „{z.title}“ löschen"><Icon name="x" size={15} /></button
              >
            </form>
          </li>
        {/each}
      </ul>
    {/if}
    <form
      method="POST"
      action="?/zielAnlegen"
      use:enhance
      class="flex flex-wrap items-center gap-2 pt-1"
    >
      <input type="hidden" name="datum" value={heute} />
      <input
        name="titel"
        placeholder="Ziel für heute…"
        required
        class="min-w-0 flex-1 rounded-md border border-border-stark bg-surface px-3 py-1.5 text-sm outline-none focus:border-accent-500"
      />
      <select
        name="prio"
        aria-label="Priorität"
        class="rounded-md border border-border-stark bg-surface px-2 py-1.5 text-sm"
      >
        <option value="A">A</option>
        <option value="B" selected>B</option>
        <option value="C">C</option>
      </select>
      <button
        type="submit"
        class="inline-flex items-center gap-1.5 rounded-md border border-accent-500 px-3 py-1.5 text-sm text-akzent hover:bg-accent-500/10"
        ><Icon name="plus" size={14} /> Ziel</button
      >
    </form>
  </section>

  <!-- Der Vorrat, eingeklappt: Kontext, nicht die Arbeit von heute. Was in
       den naechsten Tagen faellig ist, zeigt die Matrix unter „Alle“. -->
  {#if vorrat.length > 0}
    <details class="group rounded-xl border border-border bg-surface-2/40">
      <summary class="flex cursor-pointer list-none items-center gap-2 px-4 py-3 text-sm">
        <span class="text-muted"><Icon name="inbox" size={15} /></span>
        <span class="font-medium">Vorrat</span>
        <span class="text-xs text-muted">{vorrat.length} ohne Termin</span>
        <span class="flex-1"></span>
        <Icon
          name="chevron-down"
          size={15}
          class="text-muted transition-transform duration-200 group-open:rotate-180"
        />
      </summary>
      <div class="border-t border-border px-4 py-3">
        <p class="mb-2 text-xs text-muted">
          Aus diesem Vorrat schöpft „Tag planen“. Eine Aufgabe mit geschätzter Dauer lässt sich
          einplanen, eine ohne nicht.
        </p>
        <ul class="space-y-1.5">
          {#each vorrat.slice(0, 25) as a (a.id)}
            <AufgabeZeile
              aufgabe={a}
              {heute}
              projekt={a.project_id ? (projekteNach.get(a.project_id) ?? null) : null}
              liste={a.liste_id ? (listenNach.get(a.liste_id) ?? null) : null}
              notizen={data.notizenNach[a.id] ?? []}
              oeffnen={(x) => (gewaehlt = x)}
            />
          {/each}
        </ul>
        {#if vorrat.length > 25}
          <p class="mt-2 text-center text-xs text-muted">
            <a href="/alle" class="underline hover:text-text"
              >Alle {vorrat.length} Aufgaben im Vorrat ansehen</a
            >
          </p>
        {/if}
      </div>
    </details>
  {/if}

  {#if data.fehler.notizen}
    <!-- Ehrlich benennen, was fehlt: sonst sieht ein Ausfall der Notizen-App aus
         wie „keine Notiz verknuepft". -->
    <FehlerZustand kompakt ursache="Die Notizen-App antwortet gerade nicht, deshalb fehlen die verknüpften Notizen." />
  {/if}

  <p class="pt-2 text-xs text-muted">
    Termine liegen im <a href={kalenderBasis} class="underline hover:text-text">Kalender</a>,
    Notizen in <a href={notizenBasis} class="underline hover:text-text">Notizen</a>.
  </p>
</div>

<!-- Erfassen als Zeile unten wie in der App: die Liste beginnt oben, das Feld
     liegt unter dem Daumen. Am Handy ueber der festen Fussleiste des AppRahmen
     (min-h-14 plus Sicherheitsrand), sonst am unteren Rand. -->
<div class="fixed inset-x-0 bottom-[calc(3.5rem+1px+env(safe-area-inset-bottom))] z-30 border-t border-border bg-surface/95 px-3 py-2 backdrop-blur md:bottom-0 md:pb-[max(0.75rem,env(safe-area-inset-bottom))]">
  <div class="mx-auto max-w-3xl">
    <SchnellErfassen projekte={data.projekte} listen={data.listen} {heute} />
  </div>
</div>

<AufgabeDialog
  offen={bearbeitet !== null}
  aufgabe={bearbeitet}
  projekte={data.projekte} listen={data.listen}
  notizen={notizenZu}
  {notizenBasis}
  {heute}
  fehler={fehlermeldung}
  notizFehler={notizFehler}
  schliessen={() => (gewaehlt = null)}
/>
