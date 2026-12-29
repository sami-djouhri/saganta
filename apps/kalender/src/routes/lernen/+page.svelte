<script lang="ts">
  import { enhance } from '$app/forms';
  import { FehlerZustand, LeerZustand, ursacheVon } from '@saganta/ui';
  import GewohnheitenListe from '#lib/GewohnheitenListe.svelte';
  import { anteil, ERINNERUNGEN, lernstandText, terminText, type Lernziel } from '#lib/lernziel.ts';
  import type { ActionData, PageData } from './$types';

  interface Props {
    data: PageData;
    form: ActionData;
  }
  let { data, form }: Props = $props();

  const farbe = (habitId: string | null) => data.gewohnheiten.find((g) => g.id === habitId)?.color ?? '#7c7c7c';
  const gewohnheit = (habitId: string | null) => data.gewohnheiten.find((g) => g.id === habitId)?.name ?? null;

  function zahl(x: number | null | undefined): string {
    return x == null ? '' : String(Math.round(x * 10) / 10).replace('.', ',');
  }

  // Ohne Datum im Formular „Neue Prüfung“ braucht es Wochenstunden und Erinnerung.
  let neuOhneTermin = $state(true);

  const feld = 'min-h-11 rounded-lg border border-border-stark bg-surface px-3 text-text';
  const knopf = 'min-h-11 rounded-lg border border-border-stark px-4 text-sm text-muted hover:text-text';
  const haupt = 'min-h-11 rounded-lg bg-accent-500 px-4 text-sm font-medium text-accent-ink hover:bg-accent-400';
</script>

<svelte:head><title>Lernen · Saganta Kalender</title></svelte:head>

{#snippet fehlerZeile(id: string)}
  {#if form?.fehler && form.id === id}
    <p class="text-sm text-kupfer sm:col-span-2">{form.fehler}</p>
  {/if}
{/snippet}

{#snippet pruefung(z: Lernziel)}
  <details class="rounded-xl border border-border bg-surface-2/60 p-4" open={form?.id === z.id}>
    <summary class="flex cursor-pointer list-none flex-col gap-2">
      <span class="flex items-center justify-between gap-3">
        <span class="flex min-w-0 items-center gap-2">
          <span class="h-3 w-3 shrink-0 rounded-full" style:background-color={farbe(z.habit_id)}></span>
          <span class="truncate font-medium">{z.titel}</span>
        </span>
        <span class="shrink-0 font-mono text-xs tabular-nums {z.termin_offen ? 'text-warnung' : 'text-muted'}">
          {terminText(z)}
        </span>
      </span>
      <span class="h-1.5 overflow-hidden rounded-full bg-surface">
        <span class="block h-full rounded-full" style:width="{anteil(z)}%" style:background-color={farbe(z.habit_id)}></span>
      </span>
      <span class="font-mono text-xs tabular-nums text-muted">
        {zahl(z.gelernt_stunden)} von {zahl(z.stunden_bedarf)} h · {zahl(z.pensum_stunden_woche)} h pro Woche
        {#if z.pensum_geplant_stunden_woche != null && z.pensum_geplant_stunden_woche !== z.pensum_stunden_woche}
          · geplant {zahl(z.pensum_geplant_stunden_woche)} h
        {/if}
        {#if gewohnheit(z.habit_id)}· {gewohnheit(z.habit_id)}{/if}
      </span>
      {#if z.lernstand}
        <span class="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
          <span>{lernstandText(z.lernstand)}</span>
          {#if z.lernstand.bedarf_vorschlag_stunden != null && z.lernstand.bedarf_vorschlag_stunden !== z.stunden_bedarf}
            <!-- Uebernahme nur per Knopf (Owner 2026-12-07): setzt den Bedarf auf gelernt + Rest. -->
            <form method="POST" action="?/zielAendern" use:enhance>
              <input type="hidden" name="id" value={z.id} />
              <input type="hidden" name="stunden_bedarf" value={zahl(z.lernstand.bedarf_vorschlag_stunden)} />
              <!-- Der Knopf liegt in der summary: ohne stopPropagation klappte der Eintrag mit jedem Klick um. -->
              <button type="submit" onclick={(e) => e.stopPropagation()}
                class="rounded border border-border-stark px-2 py-0.5 text-xs text-muted hover:text-text">
                Bedarf {zahl(z.lernstand.bedarf_vorschlag_stunden)} h übernehmen
              </button>
            </form>
          {/if}
        </span>
      {/if}
      {#if z.termin_offen && z.erinnerung}
        <span class="text-xs text-muted">Der Kalender erinnert, den Termin zu erfragen, bis das Datum eingetragen ist.</span>
      {/if}
      {#if !z.machbar}
        <span class="text-xs text-warnung">
          {#if z.kapazitaet_stunden_woche != null}Braucht {zahl(z.pensum_stunden_woche)} h pro Woche, frei sind {zahl(z.kapazitaet_stunden_woche)} h.{:else}Mehr, als in die freie Zeit passt.{/if}{#if z.fruehestens} Machbar wäre der {terminText({ pruefung: z.fruehestens }).split(' ·')[0]}.{/if}
        </span>
      {/if}
    </summary>
    <div class="mt-4 space-y-4 border-t border-border pt-4">
      <form method="POST" action="?/zielAendern" use:enhance class="grid gap-3 sm:grid-cols-2">
        <input type="hidden" name="id" value={z.id} />
        <label class="flex flex-col gap-1 text-sm sm:col-span-2">
          <span class="text-muted">Titel</span>
          <input name="titel" maxlength="200" value={z.titel} class={feld} />
        </label>
        <label class="flex flex-col gap-1 text-sm">
          <span class="text-muted">{z.termin_offen ? 'Termin eintragen' : 'Termin'}</span>
          <input name="pruefung" type="date" value={z.pruefung ?? ''} class={feld} />
        </label>
        {#if z.termin_offen}
          <label class="flex flex-col gap-1 text-sm">
            <span class="text-muted">Bis dahin pro Woche (Stunden)</span>
            <input name="wochen_stunden" inputmode="decimal" value={zahl(z.wochen_stunden)} class={feld} />
          </label>
        {/if}
        <label class="flex flex-col gap-1 text-sm">
          <span class="text-muted">Bedarf gesamt (Stunden)</span>
          <input name="stunden_bedarf" inputmode="decimal" value={zahl(z.stunden_bedarf)} class={feld} />
        </label>
        <label class="flex flex-col gap-1 text-sm">
          <span class="text-muted">Vorher schon gelernt (Stunden)</span>
          <input name="stunden_vorher" inputmode="decimal" value={zahl(z.stunden_vorher)} class={feld} />
        </label>
        {@render fehlerZeile(z.id)}
        <div class="sm:col-span-2"><button type="submit" class={haupt}>Speichern</button></div>
      </form>
      {#if !z.termin_offen}
        <form method="POST" action="?/zielTerminOffen" use:enhance class="grid gap-3 border-t border-border pt-3 sm:grid-cols-2">
          <input type="hidden" name="id" value={z.id} />
          <p class="text-sm text-muted sm:col-span-2">
            Termin abgesagt oder verschoben? Dann wieder „Termin folgt“: der Prüfungstag verschwindet aus dem
            Kalender, es gilt ein festes Pensum, und der Kalender erinnert ans Erfragen.
          </p>
          <label class="flex flex-col gap-1 text-sm">
            <span class="text-muted">Pro Woche (Stunden)</span>
            <input name="wochen_stunden" inputmode="decimal" required
              value={zahl(z.wochen_stunden ?? z.pensum_stunden_woche)} class={feld} />
          </label>
          <label class="flex flex-col gap-1 text-sm">
            <span class="text-muted">An den Termin erinnern</span>
            <select name="erinnerung_wochen" class={feld}>
              <option value="1">{ERINNERUNGEN['1']}</option>
              <option value="2">{ERINNERUNGEN['2']}</option>
            </select>
          </label>
          <div class="sm:col-span-2"><button type="submit" class={knopf}>Termin folgt</button></div>
        </form>
      {/if}
      <div class="flex flex-wrap gap-2 border-t border-border pt-3">
        <form method="POST" action="?/zielErgebnis" use:enhance>
          <input type="hidden" name="id" value={z.id} />
          <input type="hidden" name="ergebnis" value="bestanden" />
          <button type="submit" class="{knopf} hover:text-erfolg">Bestanden</button>
        </form>
        <form method="POST" action="?/zielErgebnis" use:enhance>
          <input type="hidden" name="id" value={z.id} />
          <input type="hidden" name="ergebnis" value="nicht_bestanden" />
          <button type="submit" class={knopf}>Nicht bestanden</button>
        </form>
        <form
          method="POST"
          action="?/zielLoeschen"
          use:enhance={({ cancel }) => {
            if (!confirm(`„${z.titel}" löschen? Der Prüfungstermin im Kalender bleibt stehen.`)) cancel();
          }}
        >
          <input type="hidden" name="id" value={z.id} />
          <button type="submit" class="{knopf} hover:text-kupfer">Löschen</button>
        </form>
      </div>
    </div>
  </details>
{/snippet}

<section class="mx-auto max-w-2xl space-y-6 px-4 py-6">
  <header class="flex items-center justify-between gap-3">
    <div>
      <p class="font-mono text-xs uppercase tracking-widest text-muted">Saganta · Kalender</p>
      <h1 class="font-display text-3xl">Lernen</h1>
    </div>
    <div class="flex gap-2">
      <a href="/gewohnheiten" class="rounded-lg border border-border-stark px-4 py-2 text-sm text-muted hover:text-text">Gewohnheiten</a>
      <a href="/" class="rounded-lg border border-border-stark px-4 py-2 text-sm text-muted hover:text-text">Zurück</a>
    </div>
  </header>

  {#if data.fehler}
    <FehlerZustand ursache={ursacheVon(data.fehler, 'Der Kalender-Dienst')} />
  {/if}
  {#if form?.gespeichert}
    <p class="text-sm text-erfolg">{form.gespeichert}: gespeichert.</p>
  {/if}

  <div class="space-y-3">
    <h2 class="font-mono text-xs uppercase tracking-wider text-muted">Prüfungen</h2>
    <p class="text-sm text-muted">
      Der Kalender verteilt den Rest bis zum Termin auf die Wochen. Steht der Termin noch nicht fest,
      plant er ein festes Pensum pro Woche{#if data.kapazitaet != null}; frei sind etwa {zahl(data.kapazitaet)} h pro Woche{/if}.
    </p>
    {#each data.ziele as z (z.id)}
      {@render pruefung(z)}
    {:else}
      {#if !data.fehler}<LeerZustand kompakt text="Keine offene Prüfung." />{/if}
    {/each}

    <details class="rounded-xl border border-border bg-surface-2/60 p-4" open={form?.id === 'ziel-neu'}>
      <summary class="cursor-pointer list-none font-medium">+ Neue Prüfung</summary>
      <form method="POST" action="?/zielAnlegen" use:enhance class="mt-4 grid gap-3 border-t border-border pt-4 sm:grid-cols-2">
        <label class="flex flex-col gap-1 text-sm sm:col-span-2">
          <span class="text-muted">Titel</span>
          <input name="titel" required maxlength="200" class={feld} />
        </label>
        <label class="flex flex-col gap-1 text-sm">
          <span class="text-muted">Lernt mit</span>
          <select name="habit_id" class={feld}>
            {#each data.gewohnheiten as g (g.id)}<option value={g.id}>{g.name}</option>{/each}
            <option value="">keiner Gewohnheit</option>
          </select>
        </label>
        <label class="flex flex-col gap-1 text-sm">
          <span class="text-muted">Termin (leer = Termin folgt)</span>
          <input name="pruefung" type="date" class={feld} oninput={(e) => (neuOhneTermin = !e.currentTarget.value)} />
        </label>
        <label class="flex flex-col gap-1 text-sm">
          <span class="text-muted">Bedarf gesamt (Stunden)</span>
          <input name="stunden_bedarf" inputmode="decimal" required class={feld} />
        </label>
        <label class="flex flex-col gap-1 text-sm">
          <span class="text-muted">Vorher schon gelernt (Stunden)</span>
          <input name="stunden_vorher" inputmode="decimal" value="0" class={feld} />
        </label>
        {#if neuOhneTermin}
          <label class="flex flex-col gap-1 text-sm">
            <span class="text-muted">Bis zum Termin pro Woche (Stunden)</span>
            <input name="wochen_stunden" inputmode="decimal" required class={feld} />
          </label>
          <label class="flex flex-col gap-1 text-sm">
            <span class="text-muted">An den Termin erinnern</span>
            <select name="erinnerung_wochen" class={feld}>
              {#each Object.entries(ERINNERUNGEN) as [wert, text] (wert)}<option value={wert}>{text}</option>{/each}
            </select>
          </label>
        {/if}
        {@render fehlerZeile('ziel-neu')}
        <div class="sm:col-span-2"><button type="submit" class={haupt}>Anlegen</button></div>
      </form>
    </details>
  </div>

  {#if data.abgeschlossen.length > 0}
    <div class="space-y-2">
      <h2 class="font-mono text-xs uppercase tracking-wider text-muted">Abgeschlossen</h2>
      {#each data.abgeschlossen as z (z.id)}
        <div class="flex items-center justify-between gap-3 rounded-xl border border-border bg-surface-2/40 px-4 py-2">
          <span class="min-w-0">
            <span class="block truncate text-sm">{z.titel}</span>
            <span class="font-mono text-xs tabular-nums text-muted">
              {z.pruefung ? terminText(z) : 'ohne Termin'} · {zahl(z.gelernt_stunden)} h gelernt
            </span>
          </span>
          <span class="flex shrink-0 items-center gap-3">
            <span class="text-sm {z.ergebnis === 'bestanden' ? 'text-erfolg' : z.ergebnis ? 'text-kupfer' : 'text-muted'}">
              {z.ergebnis === 'bestanden' ? 'Bestanden' : z.ergebnis === 'nicht_bestanden' ? 'Nicht bestanden' : 'Vorbei'}
            </span>
            {#if z.erledigt}
              <form method="POST" action="?/zielErgebnis" use:enhance>
                <input type="hidden" name="id" value={z.id} />
                <input type="hidden" name="ergebnis" value="offen" />
                <button type="submit" class="text-xs text-muted hover:text-text hover:underline">zurücknehmen</button>
              </form>
            {/if}
          </span>
        </div>
      {/each}
    </div>
  {/if}

  <div class="space-y-3">
    <h2 class="font-mono text-xs uppercase tracking-wider text-muted">Lern-Gewohnheiten</h2>
    <GewohnheitenListe
      gewohnheiten={data.gewohnheiten}
      quellen={data.quellen}
      {form}
      fehler={data.fehler}
      leer="Noch keine Lern-Gewohnheit."
      vorgabe={{ category: 'lernen', learning_mode: true, session_duration_minutes: 45 }}
    />
  </div>
</section>
