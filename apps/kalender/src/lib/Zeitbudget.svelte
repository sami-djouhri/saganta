<script lang="ts">
  import { onMount } from 'svelte';
  import {
    GRENZEN,
    anfrage,
    geaendert,
    geplantSumme,
    leereAenderung,
    stunden,
    tagKurz,
    warnungTexte,
    wunschMax,
    wunschSumme,
    type ZeitbudgetAenderung,
    type ZeitbudgetAntwort,
  } from '#lib/zeitbudget.ts';

  /**
   * Zeit verteilen: Regler fuer alle Gewohnheiten, wie in der App
   * (`ZeitbudgetScreen.kt`, dort ueber der Gewohnheitenliste).
   *
   * Die Zahlen „geplant" kommen aus der Vorschau des Dienstes, nicht aus einer
   * Rechnung hier: der Planer kennt Termine, Pausen, Fokusphasen und Schlafplan.
   * Eine Vorschau plant im Dienst eine Woche auf Probe (rund 2,5 s), deshalb
   * erst, wenn der Regler 700 ms ruht.
   */

  let gespeichert = $state<ZeitbudgetAntwort | null>(null);
  let daten = $state<ZeitbudgetAntwort | null>(null);
  let aenderung = $state<ZeitbudgetAenderung>(leereAenderung());
  let laedt = $state(true);
  let rechnet = $state(false);
  let speichert = $state(false);
  let fehler = $state<string | null>(null);
  let meldung = $state<string | null>(null);
  let zeitgeber: ReturnType<typeof setTimeout> | undefined;
  /** Nur die juengste Vorschau zaehlt; eine langsame aeltere darf sie nicht ueberschreiben. */
  let lauf = 0;

  const istGeaendert = $derived(geaendert(aenderung));
  const grad = $derived(aenderung.fuellgrad ?? daten?.fuellgrad ?? 70);
  const schlaf = $derived(aenderung.schlaf_minuten ?? daten?.schlaf_minuten ?? 480);

  async function rufen(rumpf?: object): Promise<ZeitbudgetAntwort> {
    const r = await fetch('/zeitbudget', rumpf
      ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(rumpf) }
      : undefined);
    const j = (await r.json().catch(() => ({}))) as { daten?: ZeitbudgetAntwort; fehler?: string };
    if (!r.ok || !j.daten) throw new Error(j.fehler ?? 'keine Verbindung');
    return j.daten;
  }

  onMount(() => {
    laden();
    return () => clearTimeout(zeitgeber);
  });

  async function laden() {
    try {
      const d = await rufen();
      gespeichert = d;
      daten = d;
    } catch (e) {
      fehler = `Zeit verteilen braucht eine Verbindung zum Kalender: ${(e as Error).message}`;
    } finally {
      laedt = false;
    }
  }

  function regler(aendern: (a: ZeitbudgetAenderung) => void) {
    aendern(aenderung);
    meldung = null;
    clearTimeout(zeitgeber);
    zeitgeber = setTimeout(vorschau, 700);
  }

  async function vorschau() {
    const meiner = ++lauf;
    rechnet = true;
    fehler = null;
    try {
      const d = await rufen({ speichern: false, anfrage: anfrage(gespeichert?.woche, aenderung) });
      if (meiner === lauf) daten = d;
    } catch (e) {
      if (meiner === lauf) fehler = `Vorschau nicht möglich: ${(e as Error).message}`;
    } finally {
      if (meiner === lauf) rechnet = false;
    }
  }

  function verwerfen() {
    clearTimeout(zeitgeber);
    lauf++;
    rechnet = false;
    aenderung = leereAenderung();
    daten = gespeichert;
    fehler = null;
  }

  async function speichern() {
    clearTimeout(zeitgeber);
    const meiner = ++lauf;
    speichert = true;
    rechnet = false;
    fehler = null;
    try {
      const d = await rufen({ speichern: true, anfrage: anfrage(gespeichert?.woche, aenderung) });
      if (meiner !== lauf) return;
      gespeichert = d;
      daten = d;
      aenderung = leereAenderung();
      meldung = 'Gespeichert, drei Wochen neu geplant.';
    } catch (e) {
      fehler = `Nicht gespeichert: ${(e as Error).message}`;
    } finally {
      speichert = false;
    }
  }

  function zahl(ereignis: Event): number {
    return Number((ereignis.currentTarget as HTMLInputElement).value);
  }

  const zustand = $derived(
    speichert
      ? 'Wird gespeichert und neu geplant …'
      : rechnet
        ? 'Vorschau wird gerechnet …'
        : istGeaendert
          ? 'Vorschau, noch nicht gespeichert.'
          : laedt
            ? 'Zeitverteilung wird geladen …'
            : daten?.woche
              ? `Woche ab ${tagKurz(daten.woche)}`
              : '',
  );

  const karte = 'space-y-2 rounded-xl border border-border bg-surface-2/60 p-4';
  const regel = 'w-full accent-akzent';
</script>

<section class="space-y-3" aria-labelledby="zeitbudget-titel">
  <div class="flex flex-wrap items-baseline justify-between gap-2">
    <h2 id="zeitbudget-titel" class="font-display text-xl">Zeit verteilen</h2>
    {#if zustand}
      <p class="text-sm {istGeaendert ? 'text-warnung' : 'text-muted'}" aria-live="polite">{zustand}</p>
    {/if}
  </div>
  {#if fehler}<p class="text-sm text-fehler">{fehler}</p>{/if}
  {#if meldung}<p class="text-sm text-erfolg">{meldung}</p>{/if}

  {#if daten}
    {#if istGeaendert}
      <div class="flex flex-wrap gap-2">
        <button
          type="button"
          onclick={speichern}
          disabled={speichert}
          class="min-h-11 rounded-lg bg-accent-500 px-4 text-sm font-semibold text-accent-ink hover:bg-accent-400 disabled:opacity-60"
        >Speichern und neu planen</button>
        <button
          type="button"
          onclick={verwerfen}
          disabled={speichert}
          class="min-h-11 rounded-lg border border-border-stark px-4 text-sm text-muted hover:text-text disabled:opacity-60"
        >Verwerfen</button>
      </div>
    {/if}

    <div class={karte}>
      <div class="flex justify-between gap-2 text-sm"><span class="text-muted">Frei in dieser Woche</span><span class="font-semibold">{stunden(daten.frei_minuten)}</span></div>
      <div class="flex justify-between gap-2 text-sm"><span class="text-muted">Wunsch aller Gewohnheiten</span><span class="font-semibold">{stunden(wunschSumme(daten.gewohnheiten))}</span></div>
      <div class="flex justify-between gap-2 text-sm"><span class="text-muted">Geplant, mit freien Tagen</span><span class="font-semibold">{stunden(geplantSumme(daten.gewohnheiten))}</span></div>
      {#each warnungTexte(daten.warnungen) as w (w)}
        <p class="text-sm text-warnung">{w}</p>
      {/each}
    </div>

    <div class="grid gap-3 sm:grid-cols-2">
      <label class={karte}>
        <span class="flex justify-between gap-2"><span class="font-medium">Freie Tage füllen</span><span class="text-muted">{grad} %</span></span>
        <input
          type="range"
          class={regel}
          min={GRENZEN.fuellgrad.von}
          max={GRENZEN.fuellgrad.bis}
          step={GRENZEN.fuellgrad.schritt}
          value={grad}
          oninput={(e) => regler((a) => (a.fuellgrad = zahl(e)))}
        />
        <span class="block text-xs text-muted">
          So viel der freien Zeit an Urlaub, Feiertag und Wochenende, der Rest bleibt Luft.
          {#if daten.freie_tage.length}Diese Woche: {daten.freie_tage.map(tagKurz).join(', ')}{/if}
        </span>
      </label>

      <label class={karte}>
        <span class="flex justify-between gap-2"><span class="font-medium">Schlaf</span><span class="text-muted">{stunden(schlaf)}</span></span>
        <input
          type="range"
          class={regel}
          min={GRENZEN.schlaf.von}
          max={GRENZEN.schlaf.bis}
          step={GRENZEN.schlaf.schritt}
          value={schlaf}
          oninput={(e) => regler((a) => (a.schlaf_minuten = zahl(e)))}
        />
        <span class="block text-xs text-muted">Bestimmt die Bettzeit und damit, wie lang der Tag zum Planen ist.</span>
      </label>
    </div>

    {#if daten.gewohnheiten.length}
      <ul class="space-y-3">
        {#each daten.gewohnheiten as z (z.habit_id)}
          {const wunsch = $derived(aenderung.wuensche[z.habit_id] ?? z.wunsch_minuten)}
          {const laenge = $derived(aenderung.laengen[z.habit_id] ?? z.sitzung_eingestellt)}
          <li class={karte}>
            <div class="flex items-center gap-2">
              <span class="h-3 w-3 shrink-0 rounded-full" style:background-color={z.farbe ?? 'currentColor'} aria-hidden="true"></span>
              <span class="font-medium">{z.name}</span>
            </div>
            {#if z.fuellt}
              <p class="text-xs text-info">Ruht an Arbeits- und Schultagen, füllt freie Tage zuerst (Fokusphase).</p>
            {:else if z.ruht}
              <p class="text-xs text-muted">Ruht diese Woche (Fokusphase). Der Wunsch gilt danach wieder.</p>
            {/if}
            <label class="block space-y-1">
              <span class="flex flex-wrap justify-between gap-2 text-sm">
                <span>Pro Woche</span>
                <span class="text-muted">{stunden(wunsch)} · geplant {stunden(z.geplant_minuten)}</span>
              </span>
              <input
                type="range"
                class={regel}
                min={GRENZEN.wunsch.von}
                max={wunschMax(wunsch)}
                step={GRENZEN.wunsch.schritt}
                value={wunsch}
                oninput={(e) => regler((a) => (a.wuensche[z.habit_id] = zahl(e)))}
              />
            </label>
            <label class="block space-y-1">
              <span class="flex justify-between gap-2 text-sm"><span>Eine Sitzung</span><span class="text-muted">{laenge} min</span></span>
              <input
                type="range"
                class={regel}
                min={GRENZEN.laenge.von}
                max={GRENZEN.laenge.bis}
                step={GRENZEN.laenge.schritt}
                value={laenge}
                oninput={(e) => regler((a) => (a.laengen[z.habit_id] = zahl(e)))}
              />
            </label>
            {#if z.sitzung_gemessen}
              <p class="text-xs text-muted">
                Geplant wird mit {z.sitzung_minuten} min, gemessen mit dem Timer. Der Regler gilt, solange es weniger als drei Messungen gibt.
              </p>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}
  {/if}
</section>
