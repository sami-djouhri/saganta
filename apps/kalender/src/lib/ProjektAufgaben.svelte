<script lang="ts">
  import { FehlerZustand, Icon, LeerZustand, projektUrl } from '@saganta/ui';
  import { page } from '$app/state';
  import type { ProjektAufgabe } from '#lib/projektaufgaben.ts';

  let { slug, name = null }: { slug: string; name?: string | null } = $props();

  let aufgaben = $state<ProjektAufgabe[]>([]);
  let weitere = $state(0);
  let zustand = $state<'laedt' | 'da' | 'fehler'>('laedt');
  let hakt = $state<string | null>(null);
  let hakFehler = $state<string | null>(null);

  async function laden(): Promise<void> {
    zustand = 'laedt';
    try {
      const res = await fetch(`/projekt-aufgaben?slug=${encodeURIComponent(slug)}`);
      if (!res.ok) throw new Error(String(res.status));
      const daten = (await res.json()) as { aufgaben: ProjektAufgabe[]; weitere: number };
      aufgaben = daten.aufgaben;
      weitere = daten.weitere;
      zustand = 'da';
    } catch {
      zustand = 'fehler';
    }
  }

  async function abhaken(a: ProjektAufgabe): Promise<void> {
    if (hakt) return;
    hakt = a.id;
    hakFehler = null;
    try {
      const res = await fetch('/projekt-aufgaben', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ slug, aufgabe: a.id }),
      });
      if (!res.ok) throw new Error(String(res.status));
      aufgaben = aufgaben.filter((x) => x.id !== a.id);
    } catch {
      hakFehler = `„${a.titel}“ ließ sich gerade nicht abhaken.`;
    } finally {
      hakt = null;
    }
  }

  $effect(() => {
    void slug;
    void laden();
  });

  const datum = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString('de-DE', { day: 'numeric', month: 'short' });
</script>

<section class="space-y-2" aria-label="Offene Aufgaben im Projekt">
  <div class="flex items-baseline justify-between gap-2">
    <h4 class="text-xs uppercase tracking-wider text-muted">Projekt-Zeit · offene Aufgaben</h4>
    <a href={projektUrl(slug, page.url.host)} class="text-xs text-akzent hover:underline">{name ?? slug} öffnen</a>
  </div>
  {#if zustand === 'laedt'}
    <p class="text-sm text-muted">Lädt …</p>
  {:else if zustand === 'fehler'}
    <FehlerZustand kompakt ursache="Die Aufgaben des Projekts sind gerade nicht abrufbar." erneut={laden} />
  {:else if aufgaben.length === 0}
    <LeerZustand kompakt icon="circle-check" text="In diesem Projekt ist nichts offen." />
  {:else}
    <ul class="space-y-1">
      {#each aufgaben as a (a.id)}
        <li class="flex items-center gap-2 text-sm">
          <button
            type="button"
            disabled={hakt !== null}
            onclick={() => abhaken(a)}
            class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-white/5 hover:text-akzent-stark disabled:opacity-50"
            aria-label="„{a.titel}“ erledigt"
            ><Icon name={hakt === a.id ? 'refresh-cw' : 'square'} size={17} /></button
          >
          <span class="min-w-0 flex-1 break-words">{a.titel}</span>
          {#if a.prioritaet === 'hoch'}<span class="shrink-0 text-xs font-semibold text-akzent">hoch</span>{/if}
          {#if a.faellig}
            <span class="shrink-0 text-xs {a.ueberfaellig ? 'font-semibold text-fehler' : 'text-muted'}">{datum(a.faellig)}</span>
          {/if}
        </li>
      {/each}
    </ul>
    {#if weitere > 0}<p class="text-xs text-muted">und {weitere} weitere im Projekt</p>{/if}
  {/if}
  {#if hakFehler}<p class="text-xs text-fehler" role="alert">{hakFehler}</p>{/if}
</section>
