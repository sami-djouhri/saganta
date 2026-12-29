<script lang="ts">
  import { enhance } from '$app/forms';
  import { Icon } from '@saganta/ui';
  import type { Liste, Projekt } from '#lib/aufgaben-bff.ts';
  import { endeAus, schnelleingabe, startAus } from '#lib/schnelleingabe.ts';

  interface Props {
    projekte: Projekt[];
    listen?: Liste[];
    heute: string;
  }
  let { projekte, listen = [], heute }: Props = $props();

  let text = $state('');
  let heuteFaellig = $state(false);
  let feld = $state<HTMLInputElement | undefined>();

  const projektNamen = $derived(Object.fromEntries(projekte.map((p) => [p.slug ?? p.id, p.name])));
  function jetzt(): string {
    const d = new Date();
    return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  }
  const erkannt = $derived(text.trim() ? schnelleingabe(text, heute, jetzt(), projektNamen, listen) : null);
  // Ein erkanntes Datum ersetzt den Schalter.
  const mitSchalter = $derived(!erkannt?.faellig);
  const faellig = $derived(erkannt?.faellig ?? (heuteFaellig ? heute : null));
  const start = $derived(faellig && erkannt?.uhrzeit ? startAus(faellig, erkannt.uhrzeit) : null);
  const zuordnung = $derived(erkannt?.listeId ? `liste:${erkannt.listeId}` : erkannt?.projekt ? `projekt:${erkannt.projekt}` : '');
  const vorschau = $derived(
    erkannt
      ? [
          erkannt.etiketten.length ? `„${erkannt.titel}“` : null,
          ...erkannt.etiketten,
          mitSchalter ? (heuteFaellig ? 'heute fällig' : 'in den Vorrat') : null,
        ]
          .filter(Boolean)
          .join(' · ')
      : '',
  );
</script>

<form
  method="POST"
  action="?/anlegen"
  use:enhance={() =>
    async ({ result, update }) => {
      await update({ reset: false });
      if (result.type === 'success') text = '';
      // Nach dem Anlegen bleibt der Fokus im Feld: mehrere Gedanken hintereinander
      // aufzuschreiben ist der Normalfall, nicht die Ausnahme.
      feld?.focus();
    }}
  class="space-y-1"
>
  {#if vorschau}
    <p class="truncate px-4 text-xs text-akzent">{vorschau}</p>
  {/if}
  <div class="flex items-center gap-2">
    <div
      class="flex min-h-12 min-w-0 flex-1 items-center gap-1 rounded-full border border-border-stark bg-surface px-2 focus-within:border-accent-500"
    >
      {#if mitSchalter}
        <button
          type="button"
          onclick={() => (heuteFaellig = !heuteFaellig)}
          aria-pressed={heuteFaellig}
          class="relative grid size-9 shrink-0 place-items-center rounded-full before:absolute before:-inset-1 before:content-[''] {heuteFaellig ? 'text-akzent' : 'text-muted hover:text-text'}"
          title={heuteFaellig ? 'Ziel: heute fällig. Klicken für Vorrat' : 'Ziel: Vorrat. Klicken für heute fällig'}
          aria-label={heuteFaellig ? 'Ziel heute fällig, umschalten auf Vorrat' : 'Ziel Vorrat, umschalten auf heute fällig'}
          ><Icon name={heuteFaellig ? 'sun' : 'inbox'} size={17} /></button
        >
      {/if}
      <input
        bind:this={feld}
        bind:value={text}
        name="eingabe"
        required
        autocomplete="off"
        placeholder="Neue Aufgabe … morgen !hoch"
        title="Kürzel: heute, morgen, Freitag, 24.12., 9 Uhr, !hoch, !n, #Bereich oder #Projekt, 30 min"
        aria-label="Neue Aufgabe"
        class="min-w-0 flex-1 bg-transparent px-2 text-sm outline-none placeholder:text-muted"
      />
    </div>
    <!-- Die fertigen Felder; ohne JavaScript bleibt allein `titel` mit der ganzen Zeile. -->
    <input type="hidden" name="titel" value={erkannt?.titel ?? text} />
    <input type="hidden" name="prioritaet" value={erkannt?.prioritaet ?? 'mittel'} />
    <input type="hidden" name="faellig" value={faellig ?? ''} />
    <input type="hidden" name="dauer" value={erkannt?.dauerMin ?? ''} />
    <input type="hidden" name="zuordnung" value={zuordnung} />
    <input type="hidden" name="start" value={start ?? ''} />
    <input type="hidden" name="ende" value={start ? endeAus(start, erkannt?.dauerMin ?? null) : ''} />
    <button
      type="submit"
      disabled={!text.trim()}
      class="grid size-12 shrink-0 place-items-center rounded-full bg-accent-500 text-accent-ink disabled:bg-surface-2 disabled:text-muted disabled:shadow-none"
      aria-label="Aufgabe anlegen"><Icon name="arrow-right" size={18} /></button
    >
  </div>
</form>
