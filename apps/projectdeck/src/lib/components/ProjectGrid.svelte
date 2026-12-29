<script lang="ts">
  import { LeerZustand, inhaltsfarbe } from '@saganta/ui';
  import type { Project } from '#lib/types.ts';
  import { PRIORITAET, PROJECT_STATUS, PROJECT_TYPES, fmtMinutes } from '#lib/meta.ts';

  interface Props {
    projects: Project[];
    empty?: string;
  }
  let { projects, empty = 'Keine Projekte.' }: Props = $props();

  // Dedup gegen Svelte-5 each_key_duplicate (doppelte id-Keys → Hydration-Crash).
  function uniqueBy<T>(arr: readonly T[], key: (x: T) => unknown): T[] {
    const seen = new Set<unknown>();
    return arr.filter((x) => {
      const k = key(x);
      if (seen.has(k)) return false;
      seen.add(k);
      return true;
    });
  }
</script>

{#if projects.length === 0}
  <LeerZustand text={empty} icon="folder" />
{:else}
  <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
    {#each uniqueBy(projects, (x) => x.id) as p (p.id)}
      <a
        href={`/projekte/${p.slug}`}
        class="group flex flex-col gap-2 rounded-lg border border-border bg-surface-2/40 p-4 transition-colors hover:border-accent-500/60"
      >
        <div class="flex items-start justify-between gap-2">
          <span class="flex min-w-0 items-center gap-2 font-medium leading-tight group-hover:text-text">
            <!-- Farbige Kategorie aus dem Slug (seit 2026-11-28), gleich wie in Aufgaben. -->
            <span class="size-2.5 shrink-0 rounded-full" style="background-color:{inhaltsfarbe(p.slug)}" aria-hidden="true"></span>
            {p.name}
          </span>
          <span class="shrink-0 rounded border border-border px-1.5 py-0.5 text-xs text-muted"
            >Priorität {PRIORITAET[p.prioritaet]?.toLowerCase() ?? p.prioritaet}</span
          >
        </div>
        {#if p.domain}
          <span class="truncate text-xs text-muted">{p.domain}</span>
        {/if}
        <div class="flex flex-wrap gap-1 text-xs text-muted">
          <span class="rounded bg-surface px-1.5 py-0.5">{PROJECT_TYPES[p.type] ?? p.type}</span>
          <span class="rounded bg-surface px-1.5 py-0.5">{PROJECT_STATUS[p.status] ?? p.status}</span>
          {#if p.open_high}
            <span class="rounded bg-surface px-1.5 py-0.5 text-akzent">{p.open_high} hoch</span>
          {/if}
          {#if p.open_tasks}
            <span class="rounded bg-surface px-1.5 py-0.5">{p.open_tasks} offen</span>
          {/if}
          {#if p.overdue_tasks}
            <span class="rounded bg-surface px-1.5 py-0.5 text-fehler">{p.overdue_tasks} überfällig</span>
          {/if}
          {#if p.done_7d}
            <span class="rounded bg-surface px-1.5 py-0.5" title="In den letzten sieben Tagen erledigt">{p.done_7d} erledigt/7 T</span>
          {/if}
        </div>
        {#if p.next_action || p.naechste_aufgabe}
          <p class="line-clamp-2 text-xs text-muted" title={p.next_action ? undefined : "Aus der wichtigsten offenen Aufgabe"}>→ {p.next_action || p.naechste_aufgabe}</p>
        {/if}
        <!-- Fusszeile nur, wenn sie etwas zu sagen hat. Sie stand vorher immer
             da und war bei den meisten Projekten leer: `mt-auto` schob sie nach
             unten und zog jede Kachel um eine leere Zeile auseinander. -->
        {#if p.deadline_date || p.weekly_time_budget_minutes}
          <div class="mt-auto flex items-center justify-between text-xs text-muted">
            <span>{p.deadline_date ? `⏱ ${p.deadline_date}` : ''}</span>
            <span>{p.weekly_time_budget_minutes ? fmtMinutes(p.weekly_time_budget_minutes) + '/Wo' : ''}</span>
          </div>
        {/if}
      </a>
    {/each}
  </div>
{/if}
