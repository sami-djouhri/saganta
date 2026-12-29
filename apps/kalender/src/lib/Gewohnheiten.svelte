<script lang="ts">
  import { enhance } from '$app/forms';
  import { LeerZustand } from '@saganta/ui';
  import { fmtDate, fmtTime } from '#lib/cal.ts';
  import { minutengenau } from '#lib/handzeit.ts';
  import { dauerText } from '#lib/terminzeit.ts';
  import type { HabitProgress, HabitSession } from '#lib/kalender-bff.ts';

  interface Props {
    fortschritt?: HabitProgress[];
    sitzungen?: HabitSession[];
    /** Heutiges Datum (YYYY-MM-DD): setzt die Marke „Soll bis heute“ im Balken. */
    heute?: string;
  }
  let { fortschritt = [], sitzungen = [], heute }: Props = $props();

  function spanne(s: string, e: string): string {
    if (!s) return '';
    return e ? `${fmtTime(s)}–${fmtTime(e)}` : fmtTime(s);
  }

  const soll = (g: HabitProgress) => Number(g.target_hours ?? g.target_hours_per_week ?? 0);
  const ist = (g: HabitProgress) => Number(g.completed_hours ?? g.done_hours ?? 0);
  // Auf 100 begrenzen: mehr als das Wochenziel ist erlaubt und steht in der
  // Zahl daneben, ein Balken über den Rahmen hinaus sagt nichts zusätzlich.
  const anteil = (g: HabitProgress) => {
    const z = soll(g);
    return z > 0 ? Math.min(100, Math.round((ist(g) / z) * 100)) : 0;
  };

  // Wo der Balken heute stehen müsste, wenn sich das Wochenziel gleichmäßig auf
  // Mo bis So verteilt (Ende des heutigen Tags). Ein Rückstand am Montag ist
  // kein Fehler; deshalb keine Ampel, sondern diese Marke als Maßstab.
  const sollAnteil = $derived.by(() => {
    if (!heute) return null;
    const wt = (new Date(heute + 'T12:00:00Z').getUTCDay() + 6) % 7; // Mo = 0
    return Math.round(((wt + 1) / 7) * 100);
  });
  const stunden = (h: number) => dauerText(Math.round(h * 60));

  const ZUSTAND: Record<string, string> = {
    pending: 'vorgeschlagen',
    accepted: 'angenommen',
    completed: 'erledigt',
    dismissed: 'verworfen',
    cancelled: 'abgesagt',
  };

  let nachBeginn = $state('');
  let nachEnde = $state('');
  function nachtragenVorbelegen(e: Event) {
    if (!(e.currentTarget as HTMLDetailsElement).open || nachEnde) return;
    const jetzt = new Date();
    jetzt.setSeconds(0, 0);
    nachEnde = minutengenau(jetzt);
    nachBeginn = minutengenau(new Date(jetzt.getTime() - 60 * 60_000));
  }

  let offen = $derived(sitzungen.filter((s) => s.status === 'pending'));
  let geplant = $derived(sitzungen.filter((s) => s.status !== 'pending'));
</script>

<section class="space-y-4 rounded-xl border border-border bg-surface-2/40 p-4">
  <div class="flex items-baseline justify-between gap-3">
    <h3 class="font-mono text-xs uppercase tracking-wider text-muted">Gewohnheiten</h3>
    <div class="flex items-baseline gap-3">
      {#if offen.length > 0}
        <span class="text-xs font-semibold text-warnung">
          {offen.length} wartet auf Antwort
        </span>
      {/if}
      <!-- Anlegen und Aendern seit 2026-11-08 auf eigener Seite (Gleichstand-Luecke 2). -->
      <a href="/zeit" class="-my-2 py-2 text-xs text-muted underline-offset-2 hover:text-text hover:underline"
        >Zeit</a
      >
      <a href="/lernen" class="-my-2 py-2 text-xs text-muted underline-offset-2 hover:text-text hover:underline"
        >Lernen</a
      >
      <a href="/gewohnheiten" class="-my-2 py-2 text-xs text-muted underline-offset-2 hover:text-text hover:underline"
        >verwalten</a
      >
    </div>
  </div>

  {#if fortschritt.length === 0 && sitzungen.length === 0}
    <LeerZustand
      kompakt
      text="Noch keine Gewohnheit: wiederkehrende Vorhaben mit Wochenziel, deren Sitzungen der Kalender selbst in freie Fenster plant."
      knopf={{ label: 'Gewohnheit anlegen', href: '/gewohnheiten' }}
    />
  {/if}

  {#if fortschritt.length > 0}
    <ul class="space-y-3">
      {#each fortschritt as g (g.habit_id)}
        <li>
          <div class="flex items-baseline justify-between gap-3">
            <span
              class="border-l-2 pl-2 text-sm font-medium"
              style:border-color={g.color || '#4a9eff'}>{g.name}</span
            >
            <span class="shrink-0 font-mono text-xs tabular-nums text-muted">
              {stunden(ist(g))} von {stunden(soll(g))}
            </span>
          </div>
          <div
            class="relative mt-1.5 h-1.5 overflow-hidden rounded-full bg-surface"
            role="progressbar"
            aria-valuenow={anteil(g)}
            aria-valuemin="0"
            aria-valuemax="100"
            aria-label="{g.name}: {stunden(ist(g))} von {stunden(soll(g))}"
          >
            <div
              class="h-full rounded-full transition-all duration-300"
              class:bg-erfolg={anteil(g) >= 100}
              style:background-color={anteil(g) >= 100 ? null : g.color || '#4a9eff'}
              style:width="{anteil(g)}%"
            ></div>
            {#if sollAnteil !== null && sollAnteil < 100 && anteil(g) < 100}
              <div
                class="absolute inset-y-0 w-0.5 bg-text/50"
                style:left="{sollAnteil}%"
                title="Soll bis heute"
              ></div>
            {/if}
          </div>
        </li>
      {/each}
    </ul>
  {/if}

  {#if fortschritt.length > 0}
    <details class="rounded-lg border border-border bg-surface/40 px-3 py-2" ontoggle={nachtragenVorbelegen}>
      <summary class="cursor-pointer text-xs text-muted hover:text-text">Zeit nachtragen</summary>
      <form method="POST" action="?/zeitNachtragen" use:enhance={() => async ({ update }) => {
        nachEnde = '';
        await update();
      }} class="mt-2 grid gap-2 sm:grid-cols-[1fr_auto_auto_auto] sm:items-end">
        <label class="grid gap-1 text-xs text-muted">
          Gewohnheit
          <select name="habit_id" required class="rounded border border-border-stark bg-surface px-2 py-1 text-sm text-text">
            {#each fortschritt as g (g.habit_id)}
              <option value={g.habit_id}>{g.name}</option>
            {/each}
          </select>
        </label>
        <label class="grid gap-1 text-xs text-muted">
          Von
          <input type="datetime-local" name="start" required bind:value={nachBeginn}
            class="rounded border border-border-stark bg-surface px-2 py-1 text-sm text-text" />
        </label>
        <label class="grid gap-1 text-xs text-muted">
          Bis
          <input type="datetime-local" name="ende" required bind:value={nachEnde}
            class="rounded border border-border-stark bg-surface px-2 py-1 text-sm text-text" />
        </label>
        <button type="submit"
          class="rounded-lg border border-accent-500/60 bg-accent-500/10 px-3 py-1 text-xs font-semibold text-akzent hover:bg-accent-500/20"
          >Eintragen</button>
      </form>
      <p class="mt-1 text-xs leading-snug text-muted">
        Zählt aufs Wochenziel, der Rest der Woche wird danach neu geplant.
      </p>
    </details>
  {/if}

  {#if offen.length > 0}
    <div class="space-y-2">
      <h4 class="font-mono text-xs uppercase tracking-wider text-warnung">
        Wartet auf Antwort
      </h4>
      {#each offen as s (s.id)}
        <article
          class="space-y-2 rounded-lg border border-border bg-surface/60 p-3 border-l-2"
          style:border-left-color={s.habit_color || '#4a9eff'}
        >
          <div class="flex items-baseline justify-between gap-3">
            <strong class="text-sm font-medium">{s.habit_name ?? 'Gewohnheit'}</strong>
            <span class="shrink-0 font-mono text-xs tabular-nums text-muted">
              {fmtDate(s.start)} · {spanne(s.start, s.end)}
            </span>
          </div>
          <div class="flex flex-wrap gap-2">
            <form method="POST" action="?/sitzungAktion" use:enhance>
              <input type="hidden" name="id" value={s.id} />
              <input type="hidden" name="aktion" value="accepted" />
              <button
                type="submit"
                class="rounded-lg border border-accent-500/60 bg-accent-500/10 px-3 py-1 text-xs font-semibold text-akzent hover:bg-accent-500/20"
                >Annehmen</button
              >
            </form>
            <form method="POST" action="?/sitzungAktion" use:enhance>
              <input type="hidden" name="id" value={s.id} />
              <input type="hidden" name="aktion" value="dismissed" />
              <button
                type="submit"
                class="rounded-lg border border-border px-3 py-1 text-xs hover:bg-surface-2"
                >Verwerfen</button
              >
            </form>
            <form method="POST" action="?/sitzungAktion" use:enhance>
              <input type="hidden" name="id" value={s.id} />
              <input type="hidden" name="aktion" value="start_early" />
              <button
                type="submit"
                class="rounded-lg border border-border px-3 py-1 text-xs hover:bg-surface-2"
                >Jetzt starten</button
              >
            </form>
          </div>
          <p class="text-xs leading-snug text-muted">
            Verwerfen lässt den Scheduler in derselben Woche einen Ersatztermin suchen.
          </p>
        </article>
      {/each}
    </div>
  {/if}

  {#if geplant.length > 0}
    <div class="space-y-1.5">
      <h4 class="font-mono text-xs uppercase tracking-wider text-muted">Geplant</h4>
      {#each geplant as s (s.id)}
        <article
          class="flex flex-wrap items-baseline justify-between gap-2 rounded-lg border border-border border-l-2 bg-surface/40 px-3 py-2"
          style:border-left-color={s.habit_color || '#4a9eff'}
        >
          <div class="min-w-0">
            <span class="text-sm">{s.habit_name ?? 'Gewohnheit'}</span>
            <span
              class="ml-2 text-xs"
              class:text-erfolg={s.status === 'accepted'}
              class:text-muted={s.status !== 'accepted'}>{ZUSTAND[s.status] ?? s.status}</span
            >
          </div>
          <div class="flex items-baseline gap-2">
            <span class="font-mono text-xs tabular-nums text-muted">
              {fmtDate(s.start)} · {spanne(s.start, s.end)}
            </span>
            {#if s.status === 'completed' || (s.status === 'accepted' && new Date(s.end) < new Date())}
              <!-- Erledigt oder vorbei: zuruecknehmbar, ohne Neuplanung (seit 2026-11-07). -->
              <form method="POST" action="?/sitzungAktion" use:enhance>
                <input type="hidden" name="id" value={s.id} />
                <input type="hidden" name="aktion" value="nicht_gemacht" />
                <button
                  type="submit"
                  class="rounded border border-border px-2 py-0.5 text-xs text-muted hover:bg-surface-2"
                  >nicht gemacht</button
                >
              </form>
            {:else if s.status === 'accepted'}
              <form method="POST" action="?/sitzungAktion" use:enhance>
                <input type="hidden" name="id" value={s.id} />
                <input type="hidden" name="aktion" value="cancelled" />
                <button
                  type="submit"
                  class="rounded border border-border px-2 py-0.5 text-xs text-muted hover:bg-surface-2"
                  >absagen</button
                >
              </form>
            {/if}
          </div>
        </article>
      {/each}
    </div>
  {/if}
</section>
