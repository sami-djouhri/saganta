<script lang="ts">
  import { enhance } from '$app/forms';
  import { Icon, LeerZustand } from '@saganta/ui';
  import ProjektMarke from './ProjektMarke.svelte';
  import type { KalenderEvent } from '$lib/kalender-bff';
  import {
    type CalMeta,
    byStart,
    dayKeyOf,
    dayLabel,
    dayTypeKeyOf,
    DAYTYPE_LABEL,
    endNote,
    endOf,
    eventColor,
    fmtTime,
    isMultiDay,
    isPast,
    timeCol,
    uniqueBy,
    istAufgabe,
    startOf,
  } from '$lib/cal';

  interface Props {
    items: KalenderEvent[];
    selectedCalendar: string;
    calMeta: Map<string, CalMeta>;
    nowMs: number | null;
    onEdit: (ev: KalenderEvent) => void;
    /** Projektnamen je Slug fuer die Marke am Termin. */
    projektNamen?: Record<string, string>;
  }
  let { items, selectedCalendar, calMeta, nowMs, onEdit, projektNamen = {} }: Props = $props();

  const grouped = $derived.by(() => {
    const filtered = items.filter(
      (ev) =>
        !dayTypeKeyOf(ev) && // Tagestyp-Kontext gehört nicht in die Terminliste
        (!selectedCalendar || ev.calendar_id === selectedCalendar),
    );
    const map = new Map<string, KalenderEvent[]>();
    for (const ev of filtered) {
      const k = dayKeyOf(ev);
      if (!k) continue;
      const bucket = map.get(k) ?? [];
      bucket.push(ev);
      map.set(k, bucket);
    }
    for (const evs of map.values()) evs.sort(byStart);
    return Array.from(map.entries()).sort((a, b) => a[0].localeCompare(b[0]));
  });

  // Tagestyp je Kalendertag (aus Kontext-Events) → Badge in der Tages-Überschrift.
  const dayTypeByDay = $derived.by(() => {
    const map = new Map<string, string>();
    for (const ev of items) {
      const key = dayTypeKeyOf(ev);
      if (!key) continue;
      const k = dayKeyOf(ev);
      if (k && !map.has(k)) map.set(k, DAYTYPE_LABEL[key] ?? key);
    }
    return map;
  });

  /** Generierte Kalender bleiben tabu: Tagestypen und Geburtstage werden erzeugt. */
  function istVerwaltet(ev: KalenderEvent): boolean {
    const cid = ev.calendar_id ?? '';
    return /^daytype-/.test(cid) || /^system-geburtstage/.test(cid) || istAufgabe(ev);
  }

  /**
   * Löschen ist auch bei Serien-Instanzen erlaubt, seit es dafür die feinen
   * Wege gibt.
   *
   * Vorher waren bei einem Serientermin **alle** Knöpfe ausgeblendet: in der
   * Weboberfläche liess sich ein einzelner wiederkehrender Termin weder ändern
   * noch absagen. Das war richtig, solange der einzige verfügbare Weg „ganze
   * Reihe löschen" hiess, seit den zwei BFF-Routen (EXDATE/UNTIL) ist es nur
   * noch eine unnötige Sackgasse.
   */
  function istLoeschbar(ev: KalenderEvent): boolean {
    return !istVerwaltet(ev);
  }

  function istSerie(ev: KalenderEvent): boolean {
    return Boolean(ev.is_recurring_instance || ev.recurrence_rule);
  }

  /**
   * Zeitspalte in zwei Zeilen: Beginn gross, Ende klein darunter. Vorher stand
   * „08:30–09:00" in einer 4,5 rem breiten Spalte und brach am Strich um.
   */
  function zeitZeilen(ev: KalenderEvent): [string, string] {
    if (ev.all_day) return ['ganztags', ''];
    const s = fmtTime(startOf(ev));
    if (isMultiDay(ev)) return [s, 'mehrtägig'];
    const e = endOf(ev) ? fmtTime(endOf(ev)) : '';
    return [s, e && e !== s ? e : ''];
  }

  /** Der Tag, um den es geht: aus der Instanz-ID, sonst aus dem Start. */
  function vorkommenTag(ev: KalenderEvent): string {
    const id = String(ev.id ?? '');
    if (id.includes('::')) return id.split('::')[1]!.slice(0, 10);
    return dayKeyOf(ev);
  }
</script>

{#if grouped.length === 0}
  <LeerZustand icon="calendar" text={selectedCalendar ? 'Keine Termine in diesem Kalender.' : 'Keine Termine in diesem Zeitraum.'} />
{:else}
  <ol class="space-y-5">
    {#each grouped as [day, evs] (day)}
      <li class="grid grid-cols-[minmax(0,1fr)] gap-3 sm:grid-cols-[8rem_minmax(0,1fr)]">
        <h3 class="flex items-start gap-2 pt-1 font-mono text-sm uppercase tracking-wider text-muted sm:flex-col sm:gap-1">
          <span class="text-text">{dayLabel(day, nowMs)}</span>
          {#if dayTypeByDay.get(day)}
            <span class="w-fit rounded-full border border-border px-2 py-0.5 text-xs normal-case tracking-normal text-muted">
              {dayTypeByDay.get(day)}
            </span>
          {/if}
        </h3>
        <ul class="space-y-1.5">
          {#each uniqueBy(evs, (e) => e.id) as ev (ev.id)}
            {@const color = eventColor(ev, calMeta)}
            {@const [zeitOben, zeitUnten] = zeitZeilen(ev)}
            <li
              class="group flex items-start gap-2 rounded-lg border border-border bg-surface-2/60 transition-colors hover:border-border-stark {isPast(
                ev,
                nowMs,
              )
                ? 'opacity-50'
                : ''}"
            >
              <!-- Die ganze Zeile oeffnet die Terminkarte, wie in Woche und Monat.
                   Vorher ging das nur ueber einen Stift, der erst beim Ueberfahren
                   erschien: am Handy gab es aus der Agenda keinen Weg zum Termin. -->
              <button
                type="button"
                onclick={() => onEdit(ev)}
                class="flex min-w-0 flex-1 items-start gap-3 rounded-lg px-3 py-2.5 text-left"
              >
                <span class="w-16 shrink-0 font-mono leading-tight">
                  <span class="block text-xs text-text">{zeitOben}</span>
                  {#if zeitUnten}<span class="block text-[0.7rem] text-muted">{zeitUnten}</span>{/if}
                </span>
                <span class="mt-1 h-2 w-2 shrink-0 rounded-full" style="background-color:{color}"></span>
                <span class="min-w-0 flex-1">
                  <span class="flex items-center gap-1.5 font-medium">
                    <span class="truncate">{ev.title}</span>
                    {#if istSerie(ev)}<span class="shrink-0 text-muted" title="Wiederkehrend"><Icon name="refresh-cw" size={12} /></span>{/if}
                  </span>
                  {#if ev.location}
                    <span class="block truncate text-xs text-muted">📍 {ev.location}</span>
                  {/if}
                  {#if endNote(ev)}
                    <span class="block truncate text-xs text-muted">{endNote(ev)}</span>
                  {/if}
                  {#if ev.projekt}
                    <!-- Ohne Link: ein Link im Knopf ist ungueltig, zum Projekt geht es ueber die Karte. -->
                    <span class="mt-1 block"><ProjektMarke slug={ev.projekt} name={projektNamen[ev.projekt]} /></span>
                  {/if}
                </span>
              </button>
              {#if istLoeschbar(ev)}
                <!-- Nur mit Zeiger: am Handy laege ein unsichtbarer Loeschknopf unter
                     dem Finger. Dort loescht man in der Terminkarte. -->
                <div class="hidden shrink-0 items-center gap-2 self-center pr-3 text-sm opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100 [@media(hover:hover)]:flex">
                  {#if istLoeschbar(ev) && !istSerie(ev)}
                    <form method="POST" action="?/eventDelete" use:enhance>
                      <input type="hidden" name="id" value={ev.id} />
                      <button
                        type="submit"
                        class="text-muted hover:text-kupfer"
                        title="Löschen"
                        aria-label="Termin löschen"><Icon name="x" size={16} /></button
                      >
                    </form>
                  {:else if istLoeschbar(ev)}
                    <!-- Serie: nie stillschweigend die ganze Reihe. Die Auswahl
                         steht als kleines Aufklappmenü direkt am Termin, damit
                         der Unterschied beim Klicken sichtbar ist und nicht erst
                         hinterher auffällt. -->
                    <details class="relative">
                      <summary
                        class="cursor-pointer list-none text-muted hover:text-kupfer"
                        title="Serientermin absagen"
                        aria-label="Serientermin absagen"><Icon name="x" size={16} /></summary
                      >
                      <div
                        class="absolute right-0 z-20 mt-1 w-56 space-y-1 rounded-lg border border-border bg-surface-2 p-1.5 shadow-lg"
                      >
                        <p class="px-2 pb-1 pt-0.5 text-xs text-muted">
                          Wiederkehrend, was soll entfallen?
                        </p>
                        <form method="POST" action="?/eventDelete" use:enhance>
                          <input type="hidden" name="id" value={ev.id} />
                          <input type="hidden" name="modus" value="vorkommen" />
                          <input type="hidden" name="tag" value={vorkommenTag(ev)} />
                          <button
                            type="submit"
                            class="w-full rounded px-2 py-1 text-left text-xs hover:bg-surface"
                            >Nur dieser Termin</button
                          >
                        </form>
                        <form method="POST" action="?/eventDelete" use:enhance>
                          <input type="hidden" name="id" value={ev.id} />
                          <input type="hidden" name="modus" value="ab_hier" />
                          <input type="hidden" name="tag" value={vorkommenTag(ev)} />
                          <button
                            type="submit"
                            class="w-full rounded px-2 py-1 text-left text-xs hover:bg-surface"
                            >Dieser und alle folgenden</button
                          >
                        </form>
                        <form method="POST" action="?/eventDelete" use:enhance>
                          <input type="hidden" name="id" value={ev.id} />
                          <input type="hidden" name="modus" value="serie" />
                          <button
                            type="submit"
                            class="w-full rounded px-2 py-1 text-left text-xs text-kupfer hover:bg-surface"
                            >Ganze Serie löschen</button
                          >
                        </form>
                      </div>
                    </details>
                  {/if}
                </div>
              {/if}
            </li>
          {/each}
        </ul>
      </li>
    {/each}
  </ol>
{/if}
