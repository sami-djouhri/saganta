<script lang="ts">
  import { Icon } from '@saganta/ui';
  import type { KalenderEvent } from '#lib/kalender-bff.ts';
  import {
    type CalMeta,
    DAYTYPE_DOT,
    DAYTYPE_LABEL,
    DAYTYPE_TINT,
    byStart,
    dayKeyOf,
    dayTypeKeyOf,
    endMinuteOfDay,
    eventColor,
    fmtTime,
    inclusiveEndKey,
    istAufgabe,
    isMultiDay,
    localYmd,
    minutesOfDay,
  } from '#lib/cal.ts';
  import { dauerText } from '#lib/terminzeit.ts';
  import { dauerKurz, handyJeTag, istFarbe, istFenster, istJeTag, istSicht, spurAnzahl, spurLage, type IstBlock } from '#lib/istspur.ts';

  interface Props {
    days: string[]; // 7 Keys Mo–So
    today: string;
    events: KalenderEvent[];
    calMeta: Map<string, CalMeta>;
    nowMs: number | null;
    onSelectEvent: (ev: KalenderEvent) => void;
    /** Neuer Termin von bis (Minuten im Tag; 1440 = Mitternacht danach). */
    onCreateAt: (dayKey: string, vonMin: number, bisMin: number) => void;
    onMoveEvent?: (ev: KalenderEvent, tage: number, minuten: number) => void;
    onResizeEvent?: (ev: KalenderEvent, minuten: number) => void;
    konfliktIds?: Set<string>;
    /** Projektnamen je Slug für die Marke im Block. */
    projektNamen?: Record<string, string>;
    ist?: IstBlock[];
  }
  let { days, today, events, calMeta, nowMs, onSelectEvent, onCreateAt, onMoveEvent, onResizeEvent, konfliktIds = new Set(), projektNamen = {}, ist = [] }: Props = $props();

  // Breite der Ist-Spur; die Termine rücken in Tagen mit Messung um sie nach links.
  const IST_PX = 7;
  const istTage = $derived(istJeTag(ist, days));
  const handyTage = $derived(handyJeTag(ist, days));

  // Ziehen mit Zeiger-Ereignissen statt HTML5-Drag: das gibt es auf dem
  // Telefon nicht. Maus: ab 6 px Bewegung. Finger: erst nach 400 ms Halten,
  // sonst kaeme jeder Wischer zum Scrollen als Verschieben an.
  let zug = $state<{ id: string; dx: number; dy: number } | null>(null);
  let start: { x: number; y: number; t: number; breite: number; aktiv: boolean; finger: boolean } | null = null;
  let warte: ReturnType<typeof setTimeout> | undefined;
  let klickSperre = false;

  function ziehbar(ev: KalenderEvent): boolean {
    return !!onMoveEvent && !istAufgabe(ev);
  }

  function runter(e: PointerEvent, ev: KalenderEvent) {
    if (!ziehbar(ev) || e.button !== 0) return;
    const spalte = (e.currentTarget as HTMLElement).parentElement;
    start = { x: e.clientX, y: e.clientY, t: Date.now(), breite: spalte?.clientWidth ?? 100, aktiv: false, finger: e.pointerType === 'touch' };
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    if (start.finger) {
      warte = setTimeout(() => {
        if (start) { start.aktiv = true; zug = { id: ev.id, dx: 0, dy: 0 }; }
      }, 400);
    }
  }

  function bewegen(e: PointerEvent, ev: KalenderEvent) {
    if (!start) return;
    const dx = e.clientX - start.x;
    const dy = e.clientY - start.y;
    if (!start.aktiv) {
      if (start.finger) {
        // Vor dem Halten bewegt: das ist Scrollen, nicht Ziehen.
        if (Math.hypot(dx, dy) > 8) { clearTimeout(warte); start = null; }
        return;
      }
      if (Math.hypot(dx, dy) < 6) return;
      start.aktiv = true;
    }
    e.preventDefault();
    zug = { id: ev.id, dx, dy };
  }

  function hoch(ev: KalenderEvent) {
    clearTimeout(warte);
    const s = start;
    start = null;
    if (!s?.aktiv || !zug) { zug = null; return; }
    const tage = Math.round(zug.dx / s.breite);
    const minuten = Math.round((zug.dy / HOUR_H) * 4) * 15;
    zug = null;
    klickSperre = true;
    setTimeout(() => (klickSperre = false), 0);
    if (tage !== 0 || minuten !== 0) onMoveEvent?.(ev, tage, minuten);
  }

  const HOUR_H = 46; // px pro Stunde

  let dehnung = $state<{ id: string; dy: number } | null>(null);
  let dehnStart: { y: number; aktiv: boolean; finger: boolean; minDy: number } | null = null;
  let dehnWarte: ReturnType<typeof setTimeout> | undefined;
  const auf15 = (dy: number) => Math.round((dy / HOUR_H) * 4) * 15;

  function dehnRunter(e: PointerEvent, ev: KalenderEvent, dauerMin: number) {
    e.stopPropagation();
    if (!onResizeEvent || istAufgabe(ev) || e.button !== 0) return;
    const finger = e.pointerType === 'touch';
    // Höchstens bis 15 min verkürzen.
    dehnStart = { y: e.clientY, aktiv: !finger, finger, minDy: -((dauerMin - 15) / 60) * HOUR_H };
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    if (finger) {
      dehnWarte = setTimeout(() => {
        if (dehnStart) { dehnStart.aktiv = true; dehnung = { id: ev.id, dy: 0 }; }
      }, 400);
    } else {
      dehnung = { id: ev.id, dy: 0 };
    }
  }
  function dehnBewegen(e: PointerEvent, ev: KalenderEvent) {
    e.stopPropagation();
    if (!dehnStart) return;
    const dy = e.clientY - dehnStart.y;
    if (!dehnStart.aktiv) {
      if (Math.abs(dy) > 8) { clearTimeout(dehnWarte); dehnStart = null; }
      return;
    }
    e.preventDefault();
    dehnung = { id: ev.id, dy: Math.max(dehnStart.minDy, dy) };
  }
  function dehnHoch(e: PointerEvent, ev: KalenderEvent) {
    e.stopPropagation();
    clearTimeout(dehnWarte);
    const aktiv = dehnStart?.aktiv;
    dehnStart = null;
    const dy = dehnung?.dy ?? 0;
    dehnung = null;
    klickSperre = true;
    setTimeout(() => (klickSperre = false), 0);
    const minuten = auf15(dy);
    if (aktiv && minuten !== 0) onResizeEvent?.(ev, minuten);
  }
  const dauerVon = (ev: KalenderEvent) =>
    Math.max(15, endMinuteOfDay(ev) - minutesOfDay(ev.start_at ?? ev.start ?? ''));

  let aufzug = $state<{ tag: string; von: number; bis: number } | null>(null);
  let aufzugStart: { tag: string; y: number; min: number; top: number; aktiv: boolean; finger: boolean } | null = null;
  let aufzugWarte: ReturnType<typeof setTimeout> | undefined;
  const RASTER = 15;
  function minuteBei(y: number, top: number): number {
    const roh = layout.startHour * 60 + ((y - top) / HOUR_H) * 60;
    return Math.min(layout.endHour * 60, Math.max(layout.startHour * 60, roh));
  }
  function aufzugSetzen(y: number) {
    if (!aufzugStart) return;
    const jetzt = Math.round(minuteBei(y, aufzugStart.top) / RASTER) * RASTER;
    const a = aufzugStart.min;
    aufzug = jetzt >= a + RASTER
      ? { tag: aufzugStart.tag, von: a, bis: jetzt }
      : { tag: aufzugStart.tag, von: Math.min(jetzt, a), bis: a + RASTER };
  }
  function aufzugRunter(e: PointerEvent, tag: string) {
    if (e.button !== 0) return;
    const spalte = (e.currentTarget as HTMLElement).parentElement!;
    const top = spalte.getBoundingClientRect().top;
    const finger = e.pointerType === 'touch';
    const min = Math.floor(minuteBei(e.clientY, top) / RASTER) * RASTER;
    aufzugStart = { tag, y: e.clientY, min, top, aktiv: false, finger };
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    if (finger) {
      aufzugWarte = setTimeout(() => {
        if (aufzugStart) { aufzugStart.aktiv = true; aufzugSetzen(aufzugStart.y); }
      }, 400);
    }
  }
  function aufzugBewegen(e: PointerEvent) {
    if (!aufzugStart) return;
    if (!aufzugStart.aktiv) {
      const weg = Math.abs(e.clientY - aufzugStart.y);
      if (aufzugStart.finger) {
        if (weg > 8) { clearTimeout(aufzugWarte); aufzugStart = null; }
        return;
      }
      if (weg < 6) return;
      aufzugStart.aktiv = true;
    }
    e.preventDefault();
    aufzugSetzen(e.clientY);
  }
  function aufzugHoch() {
    clearTimeout(aufzugWarte);
    const s = aufzugStart;
    const z = aufzug;
    aufzugStart = null;
    aufzug = null;
    if (!s?.aktiv || !z) return;
    klickSperre = true;
    setTimeout(() => (klickSperre = false), 0);
    onCreateAt(z.tag, z.von, z.bis);
  }
  const uhrzeit = (m: number) => `${String(Math.floor(m / 60) % 24).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;

  interface Block {
    ev: KalenderEvent;
    top: number;
    height: number;
    lane: number;
    lanes: number;
  }

  // Greedy-Lane-Packing: überlappende Termine nebeneinander. Sortiert nach Start,
  // jeder Termin in die erste Spur, deren letzter Endzeitpunkt <= Start liegt.
  function packLanes(items: { ev: KalenderEvent; s: number; e: number }[]): Block[] {
    const sorted = [...items].sort((a, b) => a.s - b.s || a.e - b.e);
    const laneEnds: number[] = [];
    const withLane = sorted.map((it) => {
      let lane = laneEnds.findIndex((end) => end <= it.s);
      if (lane === -1) {
        lane = laneEnds.length;
        laneEnds.push(it.e);
      } else {
        laneEnds[lane] = it.e;
      }
      return { ...it, lane };
    });
    // Spuren-Gesamtzahl je Überlappungs-Cluster bestimmen.
    return withLane.map((it) => {
      const overlapping = withLane.filter((o) => o.s < it.e && o.e > it.s);
      const lanes = Math.max(...overlapping.map((o) => o.lane)) + 1;
      return { ev: it.ev, top: it.s, height: it.e - it.s, lane: it.lane, lanes };
    });
  }

  const layout = $derived.by(() => {
    const set = new Set(days);
    const allDay = new Map<string, KalenderEvent[]>();
    const bandsRaw = new Map<string, { ev: KalenderEvent; s: number; e: number }[]>();
    const timedRaw = new Map<string, { ev: KalenderEvent; s: number; e: number }[]>();
    let startMin = 7 * 60;
    let endMin = 21 * 60;

    for (const ev of events) {
      const dtype = dayTypeKeyOf(ev);
      const dk = dayKeyOf(ev);
      if (!dk || !set.has(dk)) {
        // Mehrtägige Ganztages-Events (Urlaub) können vor der Woche beginnen,
        // trotzdem in jedem betroffenen Wochentag zeigen.
        if (!ev.all_day) continue;
      }

      // Ganztägig / mehrtägig → obere „ganztägig"-Zeile (in jeden betroffenen Tag).
      if (ev.all_day || isMultiDay(ev)) {
        const start = dayKeyOf(ev);
        const end = inclusiveEndKey(ev);
        for (const d of days) {
          if (d >= start && d <= end) {
            const b = allDay.get(d) ?? [];
            b.push(ev);
            allDay.set(d, b);
          }
        }
        continue;
      }

      if (!set.has(dk)) continue;
      const s = minutesOfDay(ev.start_at ?? ev.start ?? '');
      const e = Math.max(s + 15, endMinuteOfDay(ev));

      if (dtype) {
        // Arbeit/Schule → schattiertes Hintergrund-Band.
        const b = bandsRaw.get(dk) ?? [];
        b.push({ ev, s, e });
        bandsRaw.set(dk, b);
      } else {
        const b = timedRaw.get(dk) ?? [];
        b.push({ ev, s, e });
        timedRaw.set(dk, b);
      }
      startMin = Math.min(startMin, Math.floor(s / 60) * 60);
      endMin = Math.max(endMin, Math.ceil(e / 60) * 60);
    }

    for (const liste of istJeTag(ist, days).values()) {
      ({ startMin, endMin } = istFenster(startMin, endMin, liste));
    }

    startMin = Math.max(0, startMin);
    endMin = Math.min(24 * 60, Math.max(endMin, startMin + 60));
    const startHour = Math.floor(startMin / 60);
    const endHour = Math.ceil(endMin / 60);
    const hours: number[] = [];
    for (let h = startHour; h < endHour; h++) hours.push(h);

    const toPx = (min: number) => ((min - startHour * 60) / 60) * HOUR_H;
    const byDay = new Map<
      string,
      { allDay: KalenderEvent[]; bands: Block[]; timed: Block[] }
    >();
    for (const d of days) {
      const bands = packLanes(bandsRaw.get(d) ?? []).map((b) => ({
        ...b,
        top: toPx(b.top),
        height: (b.height / 60) * HOUR_H,
        lanes: 1,
        lane: 0,
      }));
      const timed = packLanes(timedRaw.get(d) ?? []).map((b) => ({
        ...b,
        top: toPx(b.top),
        height: Math.max(18, (b.height / 60) * HOUR_H),
      }));
      byDay.set(d, {
        allDay: (allDay.get(d) ?? []).sort(byStart),
        bands,
        timed,
      });
    }
    return { hours, startHour, endHour, height: (endHour - startHour) * HOUR_H, byDay };
  });

  const nowInWeek = $derived(nowMs !== null && days.includes(localYmd(new Date(nowMs))));
  const nowTop = $derived.by(() => {
    if (nowMs === null) return 0;
    const min = minutesOfDay(new Date(nowMs).toISOString());
    return ((min - layout.startHour * 60) / 60) * HOUR_H;
  });
  const nowCol = $derived(nowMs !== null ? days.indexOf(localYmd(new Date(nowMs))) : -1);

  function dayHead(d: string): { wd: string; dom: string } {
    const dt = new Date(d + 'T12:00:00Z');
    return {
      wd: dt.toLocaleDateString('de-DE', { weekday: 'short', timeZone: 'UTC' }),
      dom: String(dt.getUTCDate()),
    };
  }
  // Am Handy passen sieben Spalten nicht nebeneinander (390 px: Titel als
  // „P..“, Kopfzeile überlappt). Die Woche wird dort waagerecht wischbar, mit
  // Mindestbreite je Spalte und fest stehender Stundenleiste; beim Öffnen steht
  // der heutige Tag im Bild. Am Laptop greift die Mindestbreite nicht.
  let wischer = $state<HTMLDivElement | null>(null);
  $effect(() => {
    if (!wischer || wischer.scrollWidth <= wischer.clientWidth) return;
    const idx = days.indexOf(today);
    if (idx < 0) return;
    const spalte = (wischer.scrollWidth - GUTTER_PX) / days.length;
    wischer.scrollLeft = Math.max(0, idx * spalte - spalte / 2);
  });
  const GUTTER_PX = 48;

  const langerTag = (d: string): string =>
    new Date(d + 'T12:00:00Z').toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });

  const isWeekendCol = (d: string): boolean => {
    const dow = new Date(d + 'T12:00:00Z').getUTCDay();
    return dow === 0 || dow === 6;
  };
</script>

<div class="overflow-hidden rounded-xl border border-border bg-surface-2/40">
 <div class="overflow-x-auto overscroll-x-contain" bind:this={wischer}>
 <div class="min-w-[44rem] md:min-w-0">
  <!-- Kopf: Wochentage -->
  <div class="grid border-b border-border" style="grid-template-columns: 3rem repeat(7, 1fr)">
    <div class="sticky left-0 z-20 border-r border-border bg-surface"></div>
    {#each days as d (d)}
      {const h = $derived(dayHead(d))}
      {const handy = $derived(handyTage.get(d) ?? 0)}
      <div
        class="flex flex-wrap items-center justify-center gap-x-1.5 border-r border-border/70 py-2 text-center last:border-r-0 {d === today
          ? 'bg-accent-500/[0.07]'
          : isWeekendCol(d)
            ? 'bg-black/10'
            : ''}"
      >
        <span class="text-xs uppercase tracking-wide text-muted">{h.wd}</span>
        <span
          class="grid h-6 min-w-6 place-items-center rounded-full px-1 text-sm {d === today
            ? 'bg-accent-500 font-semibold text-accent-ink'
            : 'text-text'}">{h.dom}</span
        >
        {#if handy > 0}
          <span class="flex w-full items-center justify-center gap-1 text-[11px] text-muted" title="Handyzeit, gemessen">
            <span class="h-1.5 w-1.5 rounded-full" style="background-color:var(--color-warnung)"></span>{dauerKurz(handy)}
          </span>
        {/if}
      </div>
    {/each}
  </div>

  <!-- Ganztägig-Zeile -->
  <div
    class="grid border-b border-border bg-surface/40"
    style="grid-template-columns: 3rem repeat(7, 1fr)"
  >
    <!-- Sinnbild statt „GANZTG": in 12 px passte das Wort nicht mehr in die
         3-rem-Spalte und lief in die erste Stundenzahl. -->
    <div class="sticky left-0 z-20 flex items-center justify-end border-r border-border bg-surface px-1.5 text-muted/70" title="Ganztägig">
      <Icon name="sun" size={14} />
      <span class="sr-only">Ganztägig</span>
    </div>
    {#each days as d (d)}
      {const cell = $derived(layout.byDay.get(d))}
      <div class="min-h-[1.75rem] space-y-0.5 border-r border-border/70 p-1 last:border-r-0">
        {#each cell?.allDay ?? [] as ev (ev.id + d)}
          {const dtype = $derived(dayTypeKeyOf(ev))}
          <button
            type="button"
            onclick={() => onSelectEvent(ev)}
            style={dtype && DAYTYPE_TINT[dtype]
              ? `background-color:${DAYTYPE_TINT[dtype]}`
              : `background-color:${eventColor(ev, calMeta)}22`}
            class="flex w-full items-center gap-1 truncate rounded px-1 py-0.5 text-left text-xs hover:brightness-125"
            title={ev.title}
          >
            <span
              class="h-1.5 w-1.5 shrink-0 rounded-[2px]"
              style="background-color:{dtype ? DAYTYPE_DOT[dtype] : eventColor(ev, calMeta)}"
            ></span>
            <span class="truncate">{dtype ? DAYTYPE_LABEL[dtype] : ev.title}</span>
          </button>
        {/each}
      </div>
    {/each}
  </div>

  <!-- Stunden-Grid -->
  <div class="grid" style="grid-template-columns: 3rem repeat(7, 1fr)">
    <!-- Zeit-Gutter -->
    <div class="sticky left-0 z-20 border-r border-border bg-surface" style="height:{layout.height}px">
      {#each layout.hours as h (h)}
        <div
          class="absolute right-1 font-mono text-xs text-muted {h === layout.startHour
            ? 'translate-y-0.5'
            : '-translate-y-1/2'}"
          style="top:{(h - layout.startHour) * HOUR_H}px"
        >
          {String(h).padStart(2, '0')}
        </div>
      {/each}
    </div>

    {#each days as d, col (d)}
      {const cell = $derived(layout.byDay.get(d))}
      {const istHier = $derived(istTage.get(d) ?? [])}
      {const rand = $derived(IST_PX * spurAnzahl(istHier))}
      <div
        class="relative border-r border-border/70 last:border-r-0 {d === today ? 'bg-accent-500/[0.05]' : isWeekendCol(d) ? 'bg-black/[0.07]' : ''}"
        style="height:{layout.height}px"
      >
        <!-- Stunden-Linien + Klick-Flächen zum Anlegen -->
        {#each layout.hours as h (h)}
          <button
            type="button"
            onclick={() => {
              if (klickSperre) return;
              onCreateAt(d, h * 60, h * 60 + 60);
            }}
            onpointerdown={(e) => aufzugRunter(e, d)}
            onpointermove={aufzugBewegen}
            onpointerup={aufzugHoch}
            onpointercancel={() => { clearTimeout(aufzugWarte); aufzugStart = null; aufzug = null; }}
            aria-label="Termin am {langerTag(d)} um {h}:00 anlegen"
            title="Klicken: eine Stunde · Ziehen: Spanne"
            class="absolute inset-x-0 border-t border-border/40 hover:bg-accent-500/[0.05]"
            style="top:{(h - layout.startHour) * HOUR_H}px; height:{HOUR_H}px"
          ></button>
        {/each}

        {#if aufzug?.tag === d}
          <div
            class="pointer-events-none absolute inset-x-0.5 z-10 rounded-md border border-dashed border-accent-500 bg-accent-500/20 px-1 py-0.5 text-xs tabular-nums text-text"
            style="top:{((aufzug.von - layout.startHour * 60) / 60) * HOUR_H}px; height:{((aufzug.bis - aufzug.von) / 60) * HOUR_H}px"
          >
            {uhrzeit(aufzug.von)}–{aufzug.bis >= 1440 ? '24:00' : uhrzeit(aufzug.bis)}
          </div>
        {/if}

        <!-- Arbeit/Schule-Bänder (Hintergrund) -->
        {#each cell?.bands ?? [] as b (b.ev.id + d)}
          {const dtype = $derived(dayTypeKeyOf(b.ev))}
          <div
            class="pointer-events-none absolute inset-x-0.5 rounded-sm border-l-2"
            style="top:{b.top}px; height:{b.height}px; background-color:{dtype
              ? DAYTYPE_TINT[dtype]
              : 'rgba(255,255,255,0.04)'}; border-color:{dtype ? DAYTYPE_DOT[dtype] : '#8a8aa0'}"
          >
            <span class="px-1 text-xs uppercase tracking-wide text-muted">{dtype ? DAYTYPE_LABEL[dtype] : ''}</span>
          </div>
        {/each}

        <!-- Getimte Termine -->
        {#each cell?.timed ?? [] as b (b.ev.id + d)}
          {const c = $derived(eventColor(b.ev, calMeta))}
          {const extra = $derived(dehnung?.id === b.ev.id ? (auf15(dehnung.dy) / 60) * HOUR_H : 0)}
          <button
            type="button"
            onclick={(e) => {
              e.stopPropagation();
              if (klickSperre) return;
              onSelectEvent(b.ev);
            }}
            onpointerdown={(e) => runter(e, b.ev)}
            onpointermove={(e) => bewegen(e, b.ev)}
            onpointerup={() => hoch(b.ev)}
            onpointercancel={() => { clearTimeout(warte); start = null; zug = null; }}
            class="absolute flex flex-col justify-start overflow-hidden rounded-md border-l-2 px-1 py-0.5 text-left text-xs leading-tight shadow-sm hover:brightness-125"
            style="top:{b.top}px; height:{Math.max(18, b.height + extra)}px; left:calc((100% - {rand}px) * {b.lane /
              b.lanes} + 2px); width:calc((100% - {rand}px) / {b.lanes} - 4px); background-color:{c}26; border-color:{c};{zug?.id === b.ev.id
              ? ` transform:translate(${zug.dx}px, ${zug.dy}px); z-index:20; touch-action:none; cursor:grabbing;`
              : ziehbar(b.ev) ? ' cursor:grab;' : ''}"
            title="{fmtTime(b.ev.start_at ?? b.ev.start ?? '')} {b.ev.title}{konfliktIds.has(b.ev.id) ? ' (überschneidet sich)' : ''}"
          >
            <div class="flex items-center gap-1 truncate font-medium text-text">
              {#if konfliktIds.has(b.ev.id)}
                <span class="shrink-0 text-kupfer" aria-label="Überschneidung"><Icon name="alert-triangle" size={11} /></span>
              {/if}
              <span class="truncate">{b.ev.title}</span>
              {#if b.ev.projekt}
                <span class="shrink-0 text-muted" title="Projekt „{projektNamen[b.ev.projekt] ?? b.ev.projekt}“"><Icon name="folder" size={11} /></span>
              {/if}
            </div>
            {#if b.height > 28}
              <div class="truncate tabular-nums text-muted">{fmtTime(b.ev.start_at ?? b.ev.start ?? '')}{#if b.height > 40 && dehnung?.id !== b.ev.id}–{fmtTime(b.ev.end_at ?? b.ev.end ?? '')}{/if}{#if dehnung?.id === b.ev.id}, {dauerText(dauerVon(b.ev) + auf15(dehnung.dy))}{/if}</div>
            {/if}
            {#if b.ev.projekt && b.height > 46}
              <div class="truncate text-muted">{projektNamen[b.ev.projekt] ?? b.ev.projekt}</div>
            {/if}
            {#if onResizeEvent && !istAufgabe(b.ev)}
              <!-- Griff zum Länge ziehen; ein span, weil ein Knopf im Knopf ungültig wäre. -->
              <span
                role="presentation"
                class="absolute inset-x-0 bottom-0 h-2.5 cursor-ns-resize touch-none hover:bg-white/10"
                title="Länge ziehen"
                onpointerdown={(e) => dehnRunter(e, b.ev, dauerVon(b.ev))}
                onpointermove={(e) => dehnBewegen(e, b.ev)}
                onpointerup={(e) => dehnHoch(e, b.ev)}
                onpointercancel={(e) => { e.stopPropagation(); clearTimeout(dehnWarte); dehnStart = null; dehnung = null; }}
                onclick={(e) => e.stopPropagation()}
              ></span>
            {/if}
          </button>
        {/each}

        <!-- Ist-Spur: was gemessen wurde, rechts neben dem Geplanten. -->
        {#each istHier as st, i (i)}
          {const sicht = $derived(istSicht(st, layout.startHour * 60))}
          <div
            class="absolute rounded-sm opacity-80"
            style="right:{spurLage(st, istHier).index * IST_PX}px; top:{((sicht.von - layout.startHour * 60) / 60) * HOUR_H}px; height:{Math.max(
              3,
              ((sicht.bis - sicht.von) / 60) * HOUR_H,
            )}px; width:{IST_PX - 2}px; background-color:{istFarbe(st)}"
            title="{st.titel} · {dauerText(st.minuten)} (gemessen{sicht.davor ? `, vor ${layout.startHour} Uhr` : ''}){st.detail ? `: ${st.detail}` : ''}"
          ></div>
        {/each}

        <!-- Jetzt-Linie -->
        {#if nowInWeek && col === nowCol && nowTop >= 0 && nowTop <= layout.height}
          <div class="pointer-events-none absolute inset-x-0 z-10" style="top:{nowTop}px">
            <div class="h-px bg-fehler"></div>
            <div class="absolute -left-1 -top-1 h-2 w-2 rounded-full bg-fehler"></div>
          </div>
        {/if}
      </div>
    {/each}
  </div>
 </div>
 </div>
</div>
