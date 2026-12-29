<script lang="ts">
  import { aufgabeUrl } from '@saganta/ui';
  import type { Zeitpunkt } from '#lib/types.ts';

  interface Props {
    eintraege: Zeitpunkt[];
    heute: string;
    host: string;
    projektName: (slug: string) => string;
    /** Ob an einem Eintrag das Projekt als Sprungmarke steht. */
    zeigeProjekt?: (z: Zeitpunkt) => boolean;
  }
  let { eintraege, heute, host, projektName, zeigeProjekt = () => false }: Props = $props();

  const ART_LABEL: Record<Zeitpunkt['art'], string> = {
    termin: 'Termin',
    frist: 'Frist',
    meilenstein: 'Meilenstein',
    projektfrist: 'Projekt',
    durchsicht: 'Durchsicht',
    geplant: 'Eingeplant',
  };
  const nachMonat = $derived.by(() => {
    const monate = new Map<string, Zeitpunkt[]>();
    for (const z of eintraege) {
      const m = z.datum.slice(0, 7);
      monate.set(m, [...(monate.get(m) ?? []), z]);
    }
    return [...monate.entries()];
  });
  const monatsName = (ym: string) =>
    new Date(`${ym}-01T12:00:00`).toLocaleDateString('de-DE', { month: 'long', year: 'numeric' });
  const tagKurz = (d: string) =>
    new Date(`${d}T12:00:00`).toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit' });
</script>

{#each nachMonat as [monat, liste] (monat)}
  <h3 class="mt-5 mb-2 text-xs font-medium uppercase tracking-wide text-muted first:mt-0">{monatsName(monat)}</h3>
  <ol class="relative ml-2 border-l border-border-stark">
    {#each liste as z, i (`${z.art}-${z.ref ?? z.titel}-${z.datum}-${i}`)}
      {const vorbei = $derived(z.datum < heute)}
      {const offenVorbei = $derived(vorbei && z.art !== 'termin' && z.art !== 'geplant')}
      <!-- Gelesen werden nur offene Aufgaben: Eingeplantes in der Vergangenheit ist verpasst, nicht erledigt. -->
      {const verpasst = $derived(vorbei && z.art === 'geplant')}
      <li class="relative py-1.5 pl-5 {vorbei && !offenVorbei && !verpasst ? 'opacity-55' : ''}">
        <span
          class="absolute top-[0.7rem] -left-[5px] h-2.5 w-2.5 rounded-full {z.art === 'termin'
            ? 'bg-akzent'
            : z.art === 'geplant'
              ? verpasst
                ? 'border-2 border-warnung bg-surface'
                : 'border-2 border-muted bg-surface'
              : offenVorbei
                ? 'bg-fehler'
                : 'bg-kupfer'}"
          aria-hidden="true"
        ></span>
        <div class="flex flex-wrap items-baseline gap-x-2 text-sm">
          <span class="w-full shrink-0 whitespace-nowrap tabular-nums text-muted sm:w-28">{tagKurz(z.datum)}{z.uhrzeit ? ` · ${z.uhrzeit}` : ''}</span>
          {#if z.art === 'frist' || z.art === 'geplant'}
            <a href={aufgabeUrl(z.ref ?? '', host)} class="min-w-0 hover:underline">{z.titel}</a>
          {:else}
            <span class="min-w-0">{z.titel}</span>
          {/if}
          <span class="text-xs {offenVorbei ? 'text-fehler' : verpasst ? 'text-warnung' : 'text-muted'}">{ART_LABEL[z.art]}{offenVorbei ? ', überfällig' : ''}{verpasst ? ', verpasst' : ''}{z.ende ? ` bis ${z.ende}` : ''}{z.ort ? ` · ${z.ort}` : ''}</span>
          {#if zeigeProjekt(z)}
            <a href={`/projekte/${z.projekt}`} class="ml-auto rounded bg-surface-2 px-1.5 py-0.5 text-xs text-muted hover:text-text">{projektName(z.projekt)}</a>
          {/if}
        </div>
      </li>
    {/each}
  </ol>
{/each}
