<script lang="ts">
  /**
   * Statistik einer Woche (Seite `/zeit`): Arten mit Taetigkeiten gegen die
   * Vorwoche, darunter je Wochenziel geplant gegen getan. Eigene Komponente,
   * damit die Ansichtsprobe sie mit erfundenen Daten rendern kann.
   */
  import { FehlerZustand, ursacheVon } from '@saganta/ui';
  import { breite, dauer, isoWoche, unterschied, wocheVersetzt, type Statistik } from '#lib/zeitstatistik.ts';

  interface Props {
    woche: string;
    statistik: Statistik | null;
    fehler: string | null;
  }
  let { woche, statistik, fehler }: Props = $props();

  const s = $derived(statistik);
  const groesste = $derived(Math.max(1, ...(s?.arten ?? []).flatMap((a) => [a.minuten, a.vorwoche_minuten])));
  const laufend = $derived(woche === isoWoche(new Date()));

  function tag(iso: string): string {
    const [j = 0, m = 1, t = 1] = iso.split('-').map(Number);
    return new Date(j, m - 1, t).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' });
  }

  const knopf = 'rounded-lg border border-border-stark px-4 py-2 text-sm text-muted hover:text-text';
</script>

<div class="space-y-6">
  <nav class="flex items-center justify-between gap-3" aria-label="Woche wählen">
    <a href="?woche={wocheVersetzt(woche, -1)}" class={knopf} aria-label="Vorige Woche">←</a>
    <span class="text-center font-mono text-sm tabular-nums">
      {woche.replace('-W', ' · KW ')}
      {#if s}<span class="block text-xs text-muted">{tag(s.von)} bis {tag(s.bis)}</span>{/if}
    </span>
    {#if laufend}
      <span class="min-w-11"></span>
    {:else}
      <a href="?woche={wocheVersetzt(woche, 1)}" class={knopf} aria-label="Nächste Woche">→</a>
    {/if}
  </nav>

  {#if fehler}
    <FehlerZustand ursache={ursacheVon(fehler, 'Der Kalender-Dienst')} href="?woche={woche}" />
  {/if}

  {#if s}
    <div class="space-y-3">
      <h2 class="font-mono text-xs uppercase tracking-wider text-muted">Wohin die Zeit ging</h2>
      <p class="text-sm text-muted">
        Gemessen und abgehakt: {dauer(s.minuten)}, Vorwoche {dauer(s.vorwoche_minuten)}
        ({unterschied(s.minuten, s.vorwoche_minuten)}). Der helle Balken ist diese Woche, der dunkle die Vorwoche.
      </p>
      {#each s.arten as a (a.art)}
        <details class="rounded-xl border border-border bg-surface-2/60 p-4">
          <summary class="flex cursor-pointer list-none flex-col gap-2">
            <span class="flex items-baseline justify-between gap-3">
              <span class="font-medium">{a.name}</span>
              <span class="font-mono text-xs tabular-nums text-muted">
                {dauer(a.minuten)} · {unterschied(a.minuten, a.vorwoche_minuten)}
              </span>
            </span>
            <span class="space-y-1">
              <span class="block h-1.5 overflow-hidden rounded-full bg-surface">
                <span class="block h-full rounded-full bg-akzent" style:width="{breite(a.minuten, groesste)}%"></span>
              </span>
              <span class="block h-1 overflow-hidden rounded-full bg-surface">
                <span class="block h-full rounded-full bg-muted/60" style:width="{breite(a.vorwoche_minuten, groesste)}%"></span>
              </span>
            </span>
          </summary>
          <ul class="mt-3 space-y-1 border-t border-border pt-3">
            {#each a.taetigkeiten as t (t.name)}
              <li class="flex items-baseline justify-between gap-3 text-sm">
                <span class="min-w-0 truncate">{t.name}</span>
                <span class="shrink-0 font-mono text-xs tabular-nums text-muted">
                  {dauer(t.minuten)} · Vorwoche {dauer(t.vorwoche_minuten)}
                </span>
              </li>
            {/each}
          </ul>
        </details>
      {:else}
        <p class="text-sm text-muted">
          In dieser und der Vorwoche ist nichts gemessen oder abgehakt. Zeit kommt über Timer und Haken an den
          Gewohnheiten und über die Melder (Lernstufe, Schach, Bibliothek, Fitness).
        </p>
      {/each}
    </div>

    {#if s.ziele.length > 0}
      <div class="space-y-3">
        <h2 class="font-mono text-xs uppercase tracking-wider text-muted">Geplant gegen getan</h2>
        <p class="text-sm text-muted">
          Je Wochenziel: was der Kalender eingeplant hat, was davon vorbei und nicht abgehakt ist, und was getan
          wurde (Messung und Haken zusammen, Überschneidung einmal).
        </p>
        {#each s.ziele as z (z.habit_id)}
          {const max = $derived(Math.max(1, z.ziel_minuten, z.geplant_minuten, z.getan_minuten))}
          <div class="space-y-2 rounded-xl border border-border bg-surface-2/40 p-4">
            <div class="flex items-baseline justify-between gap-3">
              <span class="flex min-w-0 items-center gap-2">
                <span class="h-3 w-3 shrink-0 rounded-full" style:background-color={z.farbe ?? '#7c7c7c'}></span>
                <span class="truncate font-medium">{z.name}</span>
              </span>
              <span class="shrink-0 font-mono text-xs tabular-nums {z.getan_minuten >= z.ziel_minuten ? 'text-erfolg' : 'text-muted'}">
                {dauer(z.getan_minuten)} von {dauer(z.ziel_minuten)}
              </span>
            </div>
            <span class="relative block h-1.5 overflow-hidden rounded-full bg-surface">
              <span class="absolute inset-y-0 left-0 rounded-full bg-muted/40" style:width="{breite(z.geplant_minuten, max)}%"></span>
              <span class="absolute inset-y-0 left-0 rounded-full" style:width="{breite(z.getan_minuten, max)}%"
                style:background-color={z.farbe ?? '#7c7c7c'}></span>
            </span>
            <p class="font-mono text-xs tabular-nums text-muted">
              geplant {dauer(z.geplant_minuten)}
              {#if z.liegen_geblieben_minuten > 0}· <span class="text-warnung">liegen geblieben {dauer(z.liegen_geblieben_minuten)}</span>{/if}
              · Vorwoche getan {dauer(z.vorwoche_getan_minuten)}
            </p>
          </div>
        {/each}
      </div>
    {/if}
  {/if}
</div>
