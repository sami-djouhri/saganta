<script lang="ts">
  import { MONATSNAMEN, tageImMonat } from '#lib/datum.ts';
  import type { TagAus } from '#lib/tagebuch-api.ts';

  interface Props {
    jahr: number;
    tage: TagAus[];
    aktuell: string;
    heute: string;
  }
  let { jahr, tage, aktuell, heute }: Props = $props();

  let nachDatum = $derived(new Map(tage.map((t) => [t.datum, t.zeichen])));

  function feld(jahr: number, monat: number, tag: number): string {
    return `${jahr}-${String(monat).padStart(2, '0')}-${String(tag).padStart(2, '0')}`;
  }

  /** Grobe Angabe der Länge. Aus Base64 wird geschätzt, nicht gerechnet: der
   * Server kennt den Klartext nicht, und ein genauer Wert wäre eine Genauigkeit,
   * die es nicht gibt. */
  function laenge(zeichen: number | undefined): string {
    if (!zeichen) return 'kein Eintrag';
    const woerter = Math.round((zeichen * 0.75) / 6 / 10) * 10;
    return woerter < 20 ? 'kurzer Eintrag' : `Eintrag, etwa ${woerter} Wörter`;
  }
</script>

<section aria-label="Übersicht {jahr}" class="mt-10">
  <h2 class="text-sm text-muted">{jahr}</h2>
  <div class="mt-2 flex flex-col gap-1.5">
    {#each MONATSNAMEN as name, index}
      {const monat = $derived(index + 1)}
      <div class="flex items-center gap-2">
        <span class="w-8 shrink-0 text-xs text-muted">{name.slice(0, 3)}</span>
        <div class="flex flex-wrap gap-1">
          {#each Array(tageImMonat(jahr, monat)) as _, i}
            {const datum = $derived(feld(jahr, monat, i + 1))}
            {const zeichen = $derived(nachDatum.get(datum))}
            {const kuenftig = $derived(datum > heute)}
            {#if kuenftig}
              <!-- Kein Link, aber weiterhin sichtbar: das Jahr soll nicht in der
                   Mitte abbrechen. Als `<span>` statt `<a>`, damit es weder im
                   Tastaturweg noch unter dem Zeiger als Ziel erscheint. -->
              <span
                title="{datum}: noch nicht"
                class="size-4 rounded-[3px] border border-border/40 bg-transparent"
              ></span>
            {:else}
              <a
                href="/?tag={datum}"
                data-sveltekit-noscroll
                title="{datum}: {laenge(zeichen)}"
                aria-label="{datum}, {laenge(zeichen)}"
                aria-current={datum === aktuell ? 'date' : undefined}
                class="size-4 rounded-[3px] border transition-colors duration-fast ease-saganta hover:border-accent-500 {datum ===
                aktuell
                  ? 'border-accent-500 ring-1 ring-accent-500'
                  : datum === heute
                    ? 'border-text'
                    : 'border-border'} {zeichen ? 'bg-muted' : 'bg-surface-2'}"
              ></a>
            {/if}
          {/each}
        </div>
      </div>
    {/each}
  </div>
  <p class="mt-2 text-xs text-muted">
    Gefüllte Felder sind Tage mit Eintrag, blasse liegen noch vor dir. Der Server kennt davon nur
    das Datum und die Länge.
  </p>
</section>
