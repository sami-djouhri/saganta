<script lang="ts">
  import type { KalenderEvent } from '#lib/kalender-bff.ts';
  import { DAYTYPE_DOT, DAYTYPE_LABEL, DAYTYPE_TINT, FEIERTAG_FARBE, monthLabel } from '#lib/cal.ts';
  import { jahrMonate, jahrTage, monatsRaster } from '#lib/jahr.ts';

  interface Props {
    jahr: number;
    today: string;
    events: KalenderEvent[];
    selectedDay: string | null;
    onSelectDay: (day: string) => void;
  }
  let { jahr, today, events, selectedDay, onSelectDay }: Props = $props();

  const tage = $derived(jahrTage(events));
  const WOCHENTAGE = ['M', 'D', 'M', 'D', 'F', 'S', 'S'];

  // Legende nur mit den Typen, die im Jahr vorkommen (wie die Monatsansicht).
  const legende = $derived.by(() => {
    const da = new Set<string>();
    let feiertag = false;
    for (const t of tage.values()) {
      if (t.typ) da.add(t.typ);
      if (t.feiertag) feiertag = true;
    }
    const e = Object.keys(DAYTYPE_LABEL)
      .filter((t) => da.has(t))
      .map((t) => ({ label: DAYTYPE_LABEL[t]!, farbe: DAYTYPE_DOT[t]! }));
    if (feiertag) e.push({ label: 'Feiertag', farbe: FEIERTAG_FARBE });
    return e;
  });

  function titel(tag: string): string {
    const t = tages(tag);
    const teile = [String(Number(tag.slice(8, 10))) + '.'];
    if (t?.feiertag) teile.push(t.feiertag);
    else if (t?.typ) teile.push(DAYTYPE_LABEL[t.typ] ?? t.typ);
    if (t?.anzahl) teile.push(t.anzahl === 1 ? '1 Termin' : `${t.anzahl} Termine`);
    return teile.join(' · ');
  }
  const tages = (k: string) => tage.get(k);
</script>

<div class="space-y-3">
  <div class="grid grid-cols-1 gap-2 sm:grid-cols-2 sm:gap-4 md:grid-cols-3 xl:grid-cols-4">
    {#each jahrMonate(jahr) as monat (monat)}
      <section class="rounded-xl border border-border bg-surface-2/40 p-1.5 sm:p-2.5" aria-label={monthLabel(monat)}>
        <a
          href="/?view=month&month={monat}"
          class="mb-1.5 block rounded px-1 text-sm font-medium hover:text-akzent {monat === today.slice(0, 7)
            ? 'text-akzent'
            : 'text-text'}">{monthLabel(monat).replace(/\s\d{4}$/, '')}</a
        >
        <div class="grid grid-cols-7 gap-0.5 text-center">
          {#each WOCHENTAGE as w, i (i)}
            <span class="text-xs {i >= 5 ? 'text-muted/80' : 'text-muted'}" aria-hidden="true">{w}</span>
          {/each}
          {#each monatsRaster(monat) as tag, i (tag ?? `leer-${i}`)}
            {#if tag}
              {const t = $derived(tages(tag))}
              {const hintergrund = $derived(tag === today ? '' : t?.feiertag ? `${FEIERTAG_FARBE}33` : t?.typ ? DAYTYPE_TINT[t.typ] : '')}
              <button
                type="button"
                onclick={() => onSelectDay(tag)}
                title={titel(tag)}
                aria-label={titel(tag)}
                aria-pressed={tag === selectedDay}
                style={hintergrund ? `background-color:${hintergrund}` : ''}
                class="relative grid aspect-square min-h-7 place-items-center rounded text-xs tabular-nums hover:ring-1 hover:ring-accent-500/60
                  {tag === today ? 'bg-accent-500 font-semibold text-accent-ink' : i % 7 >= 5 ? 'text-muted' : 'text-text'}
                  {tag === selectedDay ? 'ring-2 ring-text' : ''}"
              >
                {Number(tag.slice(8, 10))}
                {#if t?.anzahl}
                  <span
                    class="absolute bottom-0.5 size-1 rounded-full {tag === today ? 'bg-accent-ink' : 'bg-text/70'}"
                    aria-hidden="true"
                  ></span>
                {/if}
              </button>
            {:else}
              <span aria-hidden="true"></span>
            {/if}
          {/each}
        </div>
      </section>
    {/each}
  </div>
  {#if legende.length > 0}
    <div class="flex flex-wrap gap-x-4 gap-y-1 px-1">
      {#each legende as l (l.label)}
        <span class="flex items-center gap-1.5 text-xs text-muted">
          <span class="h-1 w-3 rounded-full" style="background-color:{l.farbe}"></span>
          {l.label}
        </span>
      {/each}
      <span class="flex items-center gap-1.5 text-xs text-muted">
        <span class="size-1 rounded-full bg-text/70"></span> Termine
      </span>
    </div>
  {/if}
</div>
