<script lang="ts">
  import { Icon } from '@saganta/ui';
  import type { KalenderEvent } from '#lib/kalender-bff.ts';
  import {
    type CalMeta,
    DAYTYPE_LABEL,
    DAYTYPE_DOT,
    FEIERTAG_FARBE,
    byStart,
    dayKeyOf,
    dayTypeKeyOf,
    eventColor,
    fmtTime,
    inclusiveEndKey,
    isHolidayEvent,
    isBirthdayEvent,
    monthGridDays,
    shiftDay,
  } from '#lib/cal.ts';

  interface Props {
    month: string; // YYYY-MM
    today: string; // YYYY-MM-DD (Berlin)
    events: KalenderEvent[];
    calMeta: Map<string, CalMeta>;
    selectedDay: string | null;
    onSelectDay: (day: string) => void;
    onSelectEvent: (ev: KalenderEvent) => void;
    projektNamen?: Record<string, string>;
    onNeuAmTag?: (day: string) => void;
  }
  let { month, today, events, calMeta, selectedDay, onSelectDay, onSelectEvent, projektNamen = {}, onNeuAmTag }: Props = $props();
  const tagName = (d: string) =>
    new Date(d + 'T12:00:00Z').toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });

  const gridDays = $derived(monthGridDays(month));

  // Ein Event kann sich über mehrere Tage ziehen, es soll in jeder betroffenen
  // Zelle auftauchen. Für getimte Events reicht der Starttag; ganztägige/mehrtägige
  // (z. B. Urlaub, Geburtstag) über ihre volle Spanne eintragen.
  const eventsByDay = $derived.by(() => {
    const m = new Map<string, KalenderEvent[]>();
    const push = (k: string, ev: KalenderEvent) => {
      const b = m.get(k) ?? [];
      b.push(ev);
      m.set(k, b);
    };
    for (const ev of events) {
      if (dayTypeKeyOf(ev)) continue; // Tagestyp-Kontext → Tönung, nicht als Chip
      const start = dayKeyOf(ev);
      if (!start) continue;
      const end = inclusiveEndKey(ev);
      if (ev.all_day && end > start) {
        // Ganztägige Spanne über alle Tage verteilen (Schleifen-Guard gegen
        // kaputte Daten via i-Deckel).
        let d = start;
        for (let i = 0; i < 60 && d <= end; i++) {
          push(d, ev);
          d = shiftDay(d, 1);
        }
      } else {
        push(start, ev);
      }
    }
    for (const evs of m.values()) evs.sort(byStart);
    return m;
  });

  // Tagestyp je Kalendertag (aus den Kontext-Events abgeleitet) → Tönung + Punkt.
  const dayTypeByDay = $derived.by(() => {
    const map = new Map<string, string>();
    for (const ev of events) {
      const key = dayTypeKeyOf(ev);
      if (!key) continue;
      const start = dayKeyOf(ev);
      const end = inclusiveEndKey(ev);
      let d = start;
      for (let i = 0; i < 60 && d && d <= end; i++) {
        if (!map.has(d)) map.set(d, key);
        d = shiftDay(d, 1);
      }
    }
    return map;
  });

  const legende = $derived.by(() => {
    const da = new Set<string>();
    for (const [tag, typ] of dayTypeByDay) if (tag.slice(0, 7) === month) da.add(typ);
    const eintraege = Object.keys(DAYTYPE_LABEL)
      .filter((t) => da.has(t))
      .map((t) => ({ label: DAYTYPE_LABEL[t]!, farbe: DAYTYPE_DOT[t]! }));
    const feiertag = gridDays.some((d) => d.slice(0, 7) === month && holidayTitle(d));
    if (feiertag) eintraege.push({ label: 'Feiertag', farbe: FEIERTAG_FARBE });
    return eintraege;
  });

  const isCurrentMonth = (dayKey: string): boolean => dayKey.slice(0, 7) === month;
  const isWeekend = (dayKey: string): boolean => {
    const dow = new Date(dayKey + 'T12:00:00Z').getUTCDay();
    return dow === 0 || dow === 6;
  };
  function holidayTitle(day: string): string | null {
    const evs = eventsByDay.get(day) ?? [];
    const h = evs.find(isHolidayEvent);
    return h ? h.title : null;
  }
  const WEEKDAYS = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'];
</script>

<div class="overflow-hidden rounded-xl border border-border bg-surface-2/40">
  <div class="grid grid-cols-7 border-b border-border">
    {#each WEEKDAYS as wd, i (wd)}
      <div
        class="px-2 py-2 text-center text-xs uppercase tracking-wide {i >= 5
          ? 'text-muted/80'
          : 'text-muted'}"
      >
        {wd}
      </div>
    {/each}
  </div>
  <div class="grid grid-cols-7">
    {#each gridDays as day, idx (day)}
      {const evs = $derived(eventsByDay.get(day) ?? [])}
      {const dt = $derived(dayTypeByDay.get(day))}
      {const holiday = $derived(holidayTitle(day))}
      {const chipEvs = $derived(evs.filter((e) => !isHolidayEvent(e)))}
      {const maxChips = $derived(holiday ? 2 : 3)}
      {const inMonth = $derived(isCurrentMonth(day))}
      {const isToday = $derived(day === today)}
      {const isSel = $derived(day === selectedDay)}
      {const weekend = $derived(isWeekend(day))}
      <!-- div statt button: die Termin-Chips darin sind Knoepfe, und ein Knopf
           im Knopf ist ungueltiges HTML (der Browser bricht ihn beim Laden auf,
           svelte-check warnte). Tastatur wie ein Knopf: Enter und Leertaste. -->
      <div
        role="button"
        tabindex="0"
        aria-label={tagName(day)}
        title={onNeuAmTag ? 'Doppelklick: neuer Termin' : undefined}
        onclick={() => onSelectDay(day)}
        ondblclick={(e) => {
          // Auf einem Termin-Chip bleibt der Doppelklick beim Termin.
          if ((e.target as HTMLElement).closest('button')) return;
          onNeuAmTag?.(day);
        }}
        onkeydown={(e) => {
          if (e.target === e.currentTarget && (e.key === 'Enter' || e.key === ' ')) {
            e.preventDefault();
            onSelectDay(day);
          }
        }}
        class="group relative flex min-h-14 cursor-pointer sm:min-h-[6.5rem] flex-col gap-1 border-b border-r border-border/70 p-1.5 text-left transition-colors hover:bg-accent-500/[0.06] focus:outline-none focus-visible:ring-1 focus-visible:ring-accent-500
          {idx % 7 === 6 ? 'border-r-0' : ''}
          {idx >= 35 ? 'border-b-0' : ''}
          {!inMonth ? 'opacity-45' : ''}
          {isToday ? 'bg-accent-500/[0.07]' : weekend ? 'bg-black/10' : ''}
          {isSel ? 'ring-1 ring-inset ring-accent-500' : ''}"
      >
        <!-- Tagestyp als Leiste oben in der Zelle, auch am Handy sichtbar (wie in
             der App seit 09.11.; vorher eine Toenung, die am Handy kaum auffiel). -->
        {#if dt || holiday}
          <span
            class="absolute inset-x-0 top-0 h-1"
            style="background-color:{holiday ? FEIERTAG_FARBE : DAYTYPE_DOT[dt ?? '']}"
            aria-hidden="true"
          ></span>
        {/if}
        <div class="flex items-center justify-between">
          <span
            class="grid h-6 min-w-6 place-items-center rounded-full px-1 text-xs tabular-nums
              {isToday
              ? 'bg-accent-500 font-semibold text-accent-ink'
              : weekend
                ? 'text-muted'
                : 'text-text'}"
          >
            {Number(day.slice(8, 10))}
          </span>
          <!-- Die Farbe traegt schon die Leiste oben; hier nur das Wort, und an
               einem Feiertag gar keins, denn der Feiertag geht vor (Tagestyp-Rangfolge). -->
          {#if dt && !holiday}
            <span class="hidden px-1 text-xs text-muted sm:inline">{DAYTYPE_LABEL[dt]}</span>
          {/if}
        </div>

        <!-- Am Handy ist eine Zelle gut 50 px breit; Titel wurden dort zu „0…".
             Stattdessen ein Punkt je Termin, Tippen auf den Tag zeigt die Liste
             im Tages-Detail darunter (Entscheid 08.11.). -->
        {#if chipEvs.length || holiday}
          <div class="flex flex-wrap gap-1 px-0.5 sm:hidden" aria-hidden="true">
            {#if holiday}<span class="size-1.5 rounded-full bg-accent-500"></span>{/if}
            {#each chipEvs.slice(0, 6) as ev (ev.id + day)}
              <span class="size-1.5 rounded-full" style="background-color:{eventColor(ev, calMeta)}"></span>
            {/each}
          </div>
        {/if}

        {#if holiday}
          <div class="hidden truncate rounded bg-accent-500/15 px-1 py-0.5 text-xs text-akzent sm:block" title={holiday}>
            {holiday}
          </div>
        {/if}

        <div class="hidden flex-1 flex-col gap-0.5 overflow-hidden sm:flex">
          {#each chipEvs.slice(0, maxChips) as ev (ev.id + day)}
            {const c = $derived(eventColor(ev, calMeta))}
            <button
              type="button"
              onclick={(e) => {
                e.stopPropagation();
                onSelectEvent(ev);
              }}
              class="flex items-center gap-1 rounded px-1 py-0.5 text-left text-xs leading-tight hover:bg-white/5"
              title={ev.title}
            >
              {#if ev.all_day || isBirthdayEvent(ev)}
                <span class="h-1.5 w-1.5 shrink-0 rounded-[2px]" style="background-color:{c}"></span>
                {#if isBirthdayEvent(ev)}<Icon name="cake" size={10} />{/if}<span class="truncate">{ev.title}</span>
              {:else}
                <span class="h-1.5 w-1.5 shrink-0 rounded-full" style="background-color:{c}"></span>
                <span class="truncate"><span class="text-muted">{fmtTime(ev.start_at ?? ev.start ?? '')}</span> {ev.title}</span>
              {/if}
              {#if ev.projekt}
                <span class="ml-auto shrink-0 text-muted" title="Projekt „{projektNamen[ev.projekt] ?? ev.projekt}“"><Icon name="folder" size={10} /></span>
              {/if}
            </button>
          {/each}
          {#if chipEvs.length > maxChips}
            <span class="px-1 text-xs text-muted">+{chipEvs.length - maxChips} mehr</span>
          {/if}
        </div>
      </div>
    {/each}
  </div>
  {#if legende.length > 0}
    <div class="flex flex-wrap gap-x-4 gap-y-1 border-t border-border px-3 py-2">
      {#each legende as l (l.label)}
        <span class="flex items-center gap-1.5 text-xs text-muted">
          <span class="h-1 w-3 rounded-full" style="background-color:{l.farbe}"></span>
          {l.label}
        </span>
      {/each}
    </div>
  {/if}
</div>
