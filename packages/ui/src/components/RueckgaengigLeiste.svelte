<!--
  Die eine Rückgängig-Leiste der Suite (Entscheid 2026-11-06: Löschen heißt
  überall Leiste plus 30 Tage Papierkorb). Acht Sekunden, unten mittig, wie sie
  der Kalender seit 2026-11-21 hatte; hier liegt sie, damit keine App eine eigene
  Dauer und ein eigenes Aussehen baut.

  Die Aktion ist beim Erscheinen schon gespeichert. Der Knopf ruft `aktion`
  (meist „aus dem Papierkorb holen"); die Leiste verschwindet danach von selbst.
-->
<script lang="ts">
  import { onDestroy } from 'svelte';

  interface Props {
    /** Was geschehen ist, z.B. „Aufgabe gelöscht". `null` blendet aus. */
    text: string | null;
    /** Der Rückweg. Wirft er, zeigt die Leiste die Ursache statt still zu verschwinden. */
    aktion: () => Promise<void> | void;
    /** Wird gerufen, sobald die Leiste verschwindet (Zeit um oder Rückweg genommen). */
    weg?: () => void;
    dauerMs?: number;
  }
  let { text, aktion, weg, dauerMs = 8000 }: Props = $props();

  let laeuft = $state(false);
  let fehler = $state<string | null>(null);
  let uhr: ReturnType<typeof setTimeout> | undefined;

  $effect(() => {
    clearTimeout(uhr);
    fehler = null;
    if (text) uhr = setTimeout(() => weg?.(), dauerMs);
  });
  onDestroy(() => clearTimeout(uhr));

  async function zurueck(): Promise<void> {
    clearTimeout(uhr);
    laeuft = true;
    try {
      await aktion();
      weg?.();
    } catch (e) {
      fehler = e instanceof Error ? e.message : String(e);
    } finally {
      laeuft = false;
    }
  }
</script>

{#if text}
  <div
    class="fixed inset-x-0 bottom-4 z-[60] mx-auto flex w-fit max-w-[calc(100%-2rem)] items-center gap-3 rounded-xl border border-border-stark bg-surface-2 px-4 py-2.5 text-sm shadow-2xl"
    role="status"
  >
    <span class="truncate {fehler ? 'text-fehler' : 'text-text'}"
      >{fehler ? `Rückgängig ging nicht: ${fehler}` : text}</span
    >
    <button
      type="button"
      onclick={zurueck}
      disabled={laeuft}
      class="min-h-9 shrink-0 rounded-lg px-3 font-medium text-akzent hover:bg-white/5 disabled:opacity-50"
      >{fehler ? 'Erneut versuchen' : 'Rückgängig'}</button
    >
  </div>
{/if}
