<script lang="ts">
  import { Icon, inhaltsfarbe, projektUrl } from '@saganta/ui';
  import { page } from '$app/state';
  import { dauer, nachOffen, type BudgetProjekt, type Wochenbudget } from './wochenbudget';

  let { budget, onEinplanen }: { budget: Wochenbudget; onEinplanen: (p: BudgetProjekt) => void } = $props();
  const zeilen = $derived(nachOffen(budget.projekte));
</script>

<section class="rounded-xl border border-border bg-surface-2/40 px-3 py-2.5" aria-label="Projektzeit diese Woche">
  <h2 class="mb-1.5 flex items-center gap-2 text-xs uppercase tracking-wider text-muted">
    <Icon name="clock" size={13} /> Projektzeit diese Woche
  </h2>
  <ul class="grid grid-cols-1 gap-x-5 gap-y-1.5 sm:grid-cols-2">
    {#each zeilen as p (p.slug)}
      {const anteil = $derived(Math.min(1, p.verplant_min / p.budget_min))}
      {const ueber = $derived(p.verplant_min > p.budget_min)}
      <li class="flex min-w-0 items-center gap-2 text-sm">
        <span class="size-2 shrink-0 rounded-full" style="background-color:{inhaltsfarbe(p.slug)}"></span>
        <a href={projektUrl(p.slug, page.url.host)} class="min-w-0 flex-1 truncate hover:text-akzent">{p.name}</a>
        <span class="hidden h-1.5 w-16 shrink-0 overflow-hidden rounded-full bg-surface-2 sm:block" role="presentation">
          <span class="block h-full rounded-full {ueber ? 'bg-warnung' : 'bg-accent-500'}" style="width:{anteil * 100}%"></span>
        </span>
        <span class="shrink-0 tabular-nums text-xs {ueber ? 'text-warnung' : 'text-muted'}"
          title="geleistet {dauer(p.geleistet_min)}">{dauer(p.verplant_min)} von {dauer(p.budget_min)}</span
        >
        <button
          type="button"
          onclick={() => onEinplanen(p)}
          class="relative inline-flex min-h-8 shrink-0 items-center gap-1 rounded-md px-2 text-xs before:absolute before:-inset-2 before:content-[''] text-muted hover:bg-white/5 hover:text-text"
          aria-label="Zeit für {p.name} einplanen"><Icon name="plus" size={14} /><span class="hidden sm:inline">Einplanen</span></button
        >
      </li>
    {/each}
  </ul>
  {#if budget.termine_fehlen || budget.aufgaben_fehlen}
    <p class="mt-1.5 text-xs text-fehler">
      Unvollständig: {[budget.termine_fehlen ? 'Termine' : null, budget.aufgaben_fehlen ? 'Aufgaben' : null].filter(Boolean).join(' und ')} fehlen.
    </p>
  {/if}
</section>
