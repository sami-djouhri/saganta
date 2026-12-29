<script lang="ts">
  import { tick } from 'svelte';
  import { NACHRICHT_MAX, type AssistentAntwort, type KartenOption, type Vorschlagskarte } from '#lib/assistent.ts';

  interface Zeile {
    vomNutzer: boolean;
    text: string;
    karten: Vorschlagskarte[];
    verworfen: string[];
  }

  let zeilen = $state<Zeile[]>([]);
  let eingabe = $state('');
  let laedt = $state(false);
  let fehler = $state<string | null>(null);
  /** Ausgefuehrte oder laufende Karten (Kennung je Verlauf), damit ein Doppelklick nicht zweimal anlegt. */
  let erledigt = $state<Record<string, 'laeuft' | 'fertig' | 'fehler'>>({});
  let liste: HTMLElement | undefined = $state();

  async function nachUnten() {
    await tick();
    liste?.scrollTo({ top: liste.scrollHeight, behavior: 'smooth' });
  }

  /** Sekunden, seit die laufende Frage gestartet ist (Anzeige). */
  let gewartet = $state(0);
  /** Laenger wartet die Seite nicht; der kalender-bff gibt nach 180 s auf. */
  const WARTEN_MAX_S = 200;

  /**
   * Startet die Frage als Auftrag und fragt nach, bis sie fertig ist
   * (`$lib/server/auftraege.ts`). Erst nach 250 ms, dann alle 2 s: feste
   * Regeln antworten sofort, das Modell braucht bis zu drei Minuten.
   */
  async function fragen(text: string, verlauf: { rolle: string; text: string }[]): Promise<AssistentAntwort> {
    const r = await fetch('/assistent/frage', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ nachricht: text, verlauf }),
    });
    const s = (await r.json().catch(() => ({}))) as { auftrag?: string; fehler?: string };
    if (!r.ok || !s.auftrag) throw new Error(s.fehler ?? `Antwort ${r.status}`);
    const beginn = Date.now();
    let pause = 250;
    for (;;) {
      await new Promise((w) => setTimeout(w, pause));
      pause = 2000;
      gewartet = Math.round((Date.now() - beginn) / 1000);
      const a = await fetch(`/assistent/frage?auftrag=${encodeURIComponent(s.auftrag)}`);
      const j = (await a.json().catch(() => ({}))) as {
        zustand?: string; antwort?: AssistentAntwort; fehler?: string;
      };
      if (!a.ok) throw new Error(j.fehler ?? `Antwort ${a.status}`);
      if (j.zustand === 'fertig' && j.antwort && typeof j.antwort.antwort === 'string') return j.antwort;
      if (j.zustand === 'fehler') throw new Error(j.fehler ?? 'unbekannter Fehler');
      if (gewartet > WARTEN_MAX_S) throw new Error('keine Antwort nach über drei Minuten');
    }
  }

  async function senden(e: SubmitEvent) {
    e.preventDefault();
    const text = eingabe.trim();
    if (!text || laedt) return;
    const verlauf = zeilen.map((z) => ({ rolle: z.vomNutzer ? 'nutzer' : 'assistent', text: z.text }));
    zeilen.push({ vomNutzer: true, text, karten: [], verworfen: [] });
    eingabe = '';
    laedt = true;
    gewartet = 0;
    fehler = null;
    nachUnten();
    try {
      const j = await fragen(text, verlauf);
      // Karten-Kennungen sind je Antwort k1, k2, ...; mit der Zeilennummer im ganzen Verlauf eindeutig.
      const nummer = zeilen.length;
      zeilen.push({
        vomNutzer: false,
        text: j.antwort,
        karten: (j.karten ?? []).map((k) => ({ ...k, id: `${nummer}-${k.id}` })),
        verworfen: (j.verworfen ?? []).map((v) => v.grund),
      });
    } catch (err) {
      fehler = `Der Assistent hat nicht geantwortet: ${(err as Error).message}`;
    } finally {
      laedt = false;
      nachUnten();
    }
  }

  async function ausfuehren(karte: Vorschlagskarte, option: KartenOption) {
    if (erledigt[karte.id]) return;
    erledigt[karte.id] = 'laeuft';
    fehler = null;
    try {
      const r = await fetch('/assistent/karte', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ art: karte.art, daten: option.daten }),
      });
      const j = (await r.json().catch(() => ({}))) as { ok?: boolean; antwort?: string | null; fehler?: string };
      if (!r.ok || !j.ok) throw new Error(j.fehler ?? `Antwort ${r.status}`);
      erledigt[karte.id] = 'fertig';
      if (j.antwort) {
        zeilen.push({ vomNutzer: false, text: j.antwort, karten: [], verworfen: [] });
        nachUnten();
      }
    } catch (err) {
      // Wieder freigeben: ein abgelehnter Vorschlag darf erneut versucht werden.
      erledigt[karte.id] = 'fehler';
      fehler = (err as Error).message;
    }
  }

  function neu() {
    zeilen = [];
    erledigt = {};
    fehler = null;
  }

  const knopf = 'min-h-11 rounded-lg border border-border-stark px-4 text-sm text-muted hover:text-text disabled:opacity-60';
</script>

<svelte:head><title>Assistent · Saganta Kalender</title></svelte:head>

<section class="mx-auto flex h-[calc(100dvh-4rem)] max-w-2xl flex-col gap-4 px-4 py-6">
  <header class="flex items-center justify-between gap-3">
    <div>
      <p class="font-mono text-xs uppercase tracking-widest text-muted">Saganta · Kalender</p>
      <h1 class="font-display text-3xl">Assistent</h1>
    </div>
    <div class="flex gap-2">
      {#if zeilen.length}<button type="button" class={knopf} onclick={neu} disabled={laedt}>Neu</button>{/if}
      <a href="/" class="rounded-lg border border-border-stark px-4 py-2 text-sm text-muted hover:text-text">Zurück</a>
    </div>
  </header>

  <div bind:this={liste} class="flex-1 space-y-3 overflow-y-auto" aria-live="polite">
    {#if !zeilen.length}
      <p class="text-sm text-muted">
        Schreib, was in den Kalender soll, zum Beispiel „morgen zwei Stunden Steuer“ oder „sag das Training
        diese Woche ab“. Der Assistent schlägt vor, erst dein Klick trägt ein. Das Gespräch wird nicht gespeichert.
      </p>
    {/if}
    {#each zeilen as z, i (i)}
      <div class="flex {z.vomNutzer ? 'justify-end' : 'justify-start'}">
        <div
          class="max-w-[85%] space-y-2 rounded-xl px-4 py-2 text-sm {z.vomNutzer
            ? 'bg-accent-500 text-accent-ink'
            : 'border border-border bg-surface-2/60 text-text'}"
        >
          <p class="whitespace-pre-line">{z.text}</p>
          {#each z.karten as k (k.id)}
            {const zustand = $derived(erledigt[k.id])}
            <div class="space-y-2 rounded-lg border border-border-stark bg-surface p-3">
              <p class="font-medium">{k.text}</p>
              {#if k.hinweis}<p class="text-xs text-muted">{k.hinweis}</p>{/if}
              {#if zustand === 'fertig'}
                <p class="text-xs text-erfolg">Übernommen.</p>
              {:else}
                <div class="flex flex-wrap gap-2">
                  {#each k.optionen as o, j (j)}
                    <button
                      type="button"
                      class="min-h-11 rounded-lg border border-border-stark px-3 text-sm text-text hover:bg-surface-2 disabled:opacity-60"
                      disabled={zustand === 'laeuft'}
                      onclick={() => ausfuehren(k, o)}>{o.text}</button
                    >
                  {/each}
                </div>
              {/if}
            </div>
          {/each}
          {#if z.verworfen.length}
            <details class="text-xs text-muted">
              <summary class="cursor-pointer">Nicht übernommen ({z.verworfen.length})</summary>
              <ul class="mt-1 list-disc pl-4">
                {#each z.verworfen as v, j (j)}<li>{v}</li>{/each}
              </ul>
            </details>
          {/if}
        </div>
      </div>
    {/each}
    {#if laedt}
      <p class="text-sm text-muted" aria-live="polite">
        Der Assistent denkt nach{gewartet >= 2 ? ` (${gewartet} s)` : ''} … Mit dem Modell dauert es bis zu drei Minuten.
      </p>
    {/if}
  </div>

  {#if fehler}<p class="text-sm text-fehler">{fehler}</p>{/if}

  <form class="flex gap-2" onsubmit={senden}>
    <label class="sr-only" for="assistent-eingabe">Nachricht</label>
    <input
      id="assistent-eingabe"
      class="min-h-11 flex-1 rounded-lg border border-border-stark bg-surface px-3 text-text"
      bind:value={eingabe}
      maxlength={NACHRICHT_MAX}
      placeholder="Was soll in den Kalender?"
      autocomplete="off"
      disabled={laedt}
    />
    <button
      type="submit"
      class="min-h-11 rounded-lg bg-accent-500 px-4 text-sm font-semibold text-accent-ink hover:bg-accent-400 disabled:opacity-60"
      disabled={laedt || !eingabe.trim()}>Senden</button
    >
  </form>
</section>
