<script lang="ts">
  import { enhance } from '$app/forms';
  import { LeerZustand } from '@saganta/ui';
  import type { Gewohnheit } from '#lib/gewohnheit.ts';
  import { freieQuellen, minutenText, quelleText, quellenFuer, wahlWert, type GeseheneQuelle } from '#lib/quellen.ts';

  interface Props {
    gewohnheiten: Gewohnheit[];
    quellen?: GeseheneQuelle[] | null;
    form: { fehler?: string; id?: string; gespeichert?: string } | null | undefined;
    /** Abweichende Vorgaben fuer „Neue Gewohnheit“, z.B. Art Lernen. */
    vorgabe?: Partial<Omit<Gewohnheit, 'id'>>;
    leer?: string;
    fehler?: string | null;
  }
  let { gewohnheiten, quellen = null, form, vorgabe = {}, leer = 'Noch keine Gewohnheiten.', fehler = null }: Props = $props();
  const frei = $derived(quellen ? freieQuellen(quellen) : []);
  const VERWALTET: Record<string, string> = { app: 'am Telefon gepflegt', kalender: 'vom Timer' };

  const ARTEN: Record<string, string> = {
    lernen: 'Lernen',
    lesen: 'Lesen',
    sport: 'Sport',
    hobby: 'Hobby',
    sonstige: 'Sonstiges',
  };
  const WUNSCHZEITEN: Record<string, string> = {
    '': 'Egal',
    morgens: 'Morgens',
    mittags: 'Mittags',
    nachmittags: 'Nachmittags',
    abends: 'Abends',
  };
  const ANSTRENGUNGEN: Record<string, string> = {
    '': 'Automatisch',
    leicht: 'Leicht',
    mittel: 'Mittel',
    anstrengend: 'Anstrengend',
  };

  // Vorgaben wie im Dienst (HabitCreate), damit eine hier angelegte Gewohnheit
  // genauso arbeitet wie eine aus der App.
  const NEU: Omit<Gewohnheit, 'id'> = $derived({
    name: '',
    color: '#4a9eff',
    category: 'sonstige',
    target_hours_per_week: 6,
    session_duration_minutes: 90,
    weekday_start: '17:00',
    weekday_end: '20:00',
    weekend_start: '10:00',
    weekend_end: '18:00',
    active: true,
    learning_mode: false,
    focus_block_minutes: 25,
    break_minutes: 5,
    wunschzeit: null,
    anstrengung: null,
    nur_zuhause: true,
    ...vorgabe,
  });

  let lernmodus = $state<Record<string, boolean>>({});
  const lern = (id: string, g: Omit<Gewohnheit, 'id'>) => lernmodus[id] ?? g.learning_mode;

  function zahl(x: number): string {
    return String(Math.round(x * 10) / 10).replace('.', ',');
  }

  const feld = 'min-h-11 rounded-lg border border-border-stark bg-surface px-3 text-text';
  const knopf = 'min-h-11 rounded-lg border border-border-stark px-4 text-sm text-muted hover:text-text';
</script>

{#snippet formular(id: string, g: Omit<Gewohnheit, 'id'>, aktion: string)}
  <form method="POST" action="?/{aktion}" use:enhance class="grid gap-3 sm:grid-cols-2">
    {#if id !== 'neu'}<input type="hidden" name="id" value={id} />{/if}
    <label class="flex flex-col gap-1 text-sm sm:col-span-2">
      <span class="text-muted">Name</span>
      <input name="name" required maxlength="200" value={g.name} class={feld} />
    </label>
    <label class="flex flex-col gap-1 text-sm">
      <span class="text-muted">Art</span>
      <select name="category" class={feld}>
        {#each Object.entries(ARTEN) as [wert, text] (wert)}
          <option value={wert} selected={g.category === wert}>{text}</option>
        {/each}
      </select>
    </label>
    <label class="flex flex-col gap-1 text-sm">
      <span class="text-muted">Farbe</span>
      <input type="color" name="color" value={g.color} class="{feld} w-20 py-1" />
    </label>
    <label class="flex flex-col gap-1 text-sm">
      <span class="text-muted">Ziel je Woche (Stunden)</span>
      <input name="target_hours_per_week" inputmode="decimal" required value={zahl(g.target_hours_per_week)} class={feld} />
    </label>
    <label class="flex flex-col gap-1 text-sm">
      <span class="text-muted">Länge einer Sitzung (Minuten)</span>
      <input name="session_duration_minutes" type="number" min="15" max="480" step="5" required value={g.session_duration_minutes} class={feld} />
    </label>
    <!-- Die Fenster je Wochentag wertet der Planer seit 2026-11-08 nicht mehr
         aus; sie gehen unveraendert mit. Die Lage steuert die Wunschzeit. -->
    <input type="hidden" name="weekday_start" value={g.weekday_start} />
    <input type="hidden" name="weekday_end" value={g.weekday_end} />
    <input type="hidden" name="weekend_start" value={g.weekend_start} />
    <input type="hidden" name="weekend_end" value={g.weekend_end} />
    <label class="flex flex-col gap-1 text-sm">
      <span class="text-muted">Wunschzeit</span>
      <select name="wunschzeit" class={feld}>
        {#each Object.entries(WUNSCHZEITEN) as [wert, text] (wert)}
          <option value={wert} selected={(g.wunschzeit ?? '') === wert}>{text}</option>
        {/each}
      </select>
      {#if !g.wunschzeit && g.wunschzeit_gelernt && WUNSCHZEITEN[g.wunschzeit_gelernt]}
        <span class="text-xs text-muted">Gelernt aus deiner gemessenen Zeit: {WUNSCHZEITEN[g.wunschzeit_gelernt]}</span>
      {/if}
    </label>
    <label class="flex flex-col gap-1 text-sm">
      <span class="text-muted">Anstrengung</span>
      <select name="anstrengung" class={feld}>
        {#each Object.entries(ANSTRENGUNGEN) as [wert, text] (wert)}
          <option value={wert} selected={(g.anstrengung ?? '') === wert}
            >{text}{wert === '' && !g.anstrengung && g.anstrengung_wirksam && ANSTRENGUNGEN[g.anstrengung_wirksam]
              ? ` (${ANSTRENGUNGEN[g.anstrengung_wirksam]})`
              : ''}</option
          >
        {/each}
      </select>
    </label>
    <label class="flex min-h-11 items-center gap-2 text-sm text-muted sm:col-span-2">
      <input
        type="checkbox"
        name="learning_mode"
        checked={lern(id, g)}
        onchange={(e) => (lernmodus[id] = e.currentTarget.checked)}
      />
      Lernmodus (Fokusblöcke mit Pausen)
    </label>
    <label class="flex items-start gap-2 text-sm">
      <input type="checkbox" name="nur_zuhause" checked={g.nur_zuhause ?? true} />
      <span>Nur zuhause <span class="block text-xs text-muted">Wird neu gelegt, wenn du zur Zeit nicht zuhause bist.</span></span>
    </label>
    {#if lern(id, g)}
      <label class="flex flex-col gap-1 text-sm">
        <span class="text-muted">Fokusblock (Minuten)</span>
        <input name="focus_block_minutes" type="number" min="5" max="120" value={g.focus_block_minutes} class={feld} />
      </label>
      <label class="flex flex-col gap-1 text-sm">
        <span class="text-muted">Pause (Minuten)</span>
        <input name="break_minutes" type="number" min="1" max="30" value={g.break_minutes} class={feld} />
      </label>
    {/if}
    {#if form?.fehler && form.id === id}
      <p class="text-sm text-kupfer sm:col-span-2">{form.fehler}</p>
    {/if}
    <div class="sm:col-span-2">
      <button type="submit" class="min-h-11 rounded-lg bg-accent-500 px-4 text-sm font-medium text-accent-ink hover:bg-accent-400">
        {id === 'neu' ? 'Anlegen' : 'Speichern'}
      </button>
    </div>
  </form>
{/snippet}

<!-- Woher gemessene Zeit aufs Wochenziel zaehlt. Vorher ging das ausser fuers Telefon nur per SQL. -->
{#snippet messquellen(id: string, alle: GeseheneQuelle[])}
  {const eigene = $derived(quellenFuer(alle, id))}
  <div class="space-y-2 border-t border-border pt-3 text-sm">
    <p class="text-muted">Messquellen <span class="text-xs">(zählen aufs Wochenziel, letzte 60 Tage)</span></p>
    {#each eigene as q (q.dienst + '/' + q.kennung)}
      <div class="flex flex-wrap items-center justify-between gap-2">
        <span>{quelleText(q)} <span class="font-mono text-xs tabular-nums text-muted">{minutenText(q.minuten)}</span></span>
        {#if q.verwaltet}
          <span class="text-xs text-muted">{VERWALTET[q.verwaltet] ?? q.verwaltet}</span>
        {:else if q.quelle_id}
          <form method="POST" action="?/quelleLoesen" use:enhance>
            <input type="hidden" name="id" value={id} />
            <input type="hidden" name="quelle_id" value={q.quelle_id} />
            <button type="submit" class="{knopf} hover:text-kupfer">Lösen</button>
          </form>
        {/if}
      </div>
    {:else}
      <p class="text-xs text-muted">Keine. Gezählt wird nur, was du abhakst oder mit dem Timer misst.</p>
    {/each}
    {#if frei.length > 0}
      <form method="POST" action="?/quelleHaengen" use:enhance class="flex flex-wrap items-center gap-2">
        <input type="hidden" name="id" value={id} />
        <select name="quelle" class={feld} aria-label="Quelle dazu">
          {#each frei as q (q.dienst + '/' + q.kennung)}
            <option value={wahlWert(q)}>{quelleText(q)} · {minutenText(q.minuten)}</option>
          {/each}
        </select>
        <button type="submit" class={knopf}>Verknüpfen</button>
      </form>
    {/if}
  </div>
{/snippet}

  {#each gewohnheiten as g (g.id)}
    <details class="rounded-xl border border-border bg-surface-2/60 p-4" open={form?.id === g.id}>
      <summary class="flex cursor-pointer list-none items-center justify-between gap-3">
        <span class="flex min-w-0 items-center gap-2">
          <span class="h-3 w-3 shrink-0 rounded-full" style:background-color={g.color}></span>
          <span class="truncate font-medium {g.active ? '' : 'text-muted'}">{g.name}</span>
          {#if !g.active}<span class="text-xs text-muted">pausiert</span>{/if}
        </span>
        <span class="shrink-0 font-mono text-xs tabular-nums text-muted">
          {ARTEN[g.category] ?? g.category} · {zahl(g.target_hours_per_week)} h/Woche · {g.session_duration_minutes} min
        </span>
      </summary>
      <div class="mt-4 space-y-4 border-t border-border pt-4">
        {@render formular(g.id, g, 'aendern')}
        {#if quellen}{@render messquellen(g.id, quellen)}{/if}
        <div class="flex flex-wrap gap-2 border-t border-border pt-3">
          <form method="POST" action="?/pausieren" use:enhance>
            <input type="hidden" name="id" value={g.id} />
            <input type="hidden" name="aktiv" value={g.active ? '0' : '1'} />
            <button type="submit" class={knopf}>{g.active ? 'Pausieren' : 'Fortsetzen'}</button>
          </form>
          <form
            method="POST"
            action="?/loeschen"
            use:enhance={({ cancel }) => {
              if (!confirm(`„${g.name}" löschen? Auch die erledigten Sitzungen verschwinden aus der Statistik. Pausieren behält sie.`)) cancel();
            }}
          >
            <input type="hidden" name="id" value={g.id} />
            <button type="submit" class="{knopf} hover:text-kupfer">Löschen</button>
          </form>
        </div>
      </div>
    </details>
  {:else}
    {#if !fehler}
      <LeerZustand kompakt text={leer} />
    {/if}
  {/each}

  <details class="rounded-xl border border-border bg-surface-2/60 p-4" open={form?.id === 'neu' || gewohnheiten.length === 0}>
    <summary class="cursor-pointer list-none font-medium">+ Neue Gewohnheit</summary>
    <div class="mt-4 border-t border-border pt-4">
      {@render formular('neu', NEU, 'anlegen')}
    </div>
  </details>
