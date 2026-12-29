<script lang="ts">
  import { onMount } from 'svelte';
  import { deserialize, enhance } from '$app/forms';
  import { FehlerZustand, Icon, LeerZustand, appUrlById } from '@saganta/ui';
  import { page } from '$app/state';
  import type { ActionData, PageData } from './$types';
  import type { KalenderEvent, Konflikt, KonfliktVorschlag, KonfliktWeg } from '#lib/kalender-bff.ts';
  import QuickCapture from '#lib/QuickCapture.svelte';
  import SekretaerHeute from '#lib/SekretaerHeute.svelte';
  import AktivitaetsInsights from '#lib/AktivitaetsInsights.svelte';
  import AktivitaetsFeedback from '#lib/AktivitaetsFeedback.svelte';
  import Gewohnheiten from '#lib/Gewohnheiten.svelte';
  import JetztDran from '#lib/JetztDran.svelte';
  import Rueckfragen from '#lib/Rueckfragen.svelte';
  import Anwesenheit from '#lib/Anwesenheit.svelte';
  import RueckblickKarte from '#lib/RueckblickKarte.svelte';
  import YearGrid from '#lib/YearGrid.svelte';
  import { rueckblickMoeglich } from '#lib/rueckblick.ts';
  import { dauerKurzText, tageszeit } from '#lib/tageszeit.ts';
  import { notizKennung } from '#lib/terminkennung.ts';
  import MonthGrid from '#lib/MonthGrid.svelte';
  import WeekGrid from '#lib/WeekGrid.svelte';
  import ProjektzeitWoche from '#lib/ProjektzeitWoche.svelte';
  import { vorschlagMinuten, vorschlagZeit, type BudgetProjekt } from '#lib/wochenbudget.ts';
  import AgendaList from '#lib/AgendaList.svelte';
  import EventModal from '#lib/EventModal.svelte';
  import TerminKarte from '#lib/TerminKarte.svelte';
  import type { Schnellgriff } from '#lib/terminkarte.ts';
  import ProjektMarke from '#lib/ProjektMarke.svelte';
  import Tagesdecke from '#lib/Tagesdecke.svelte';
  import { rueckwegLoeschen, rueckwegZeit, verschoben, type Rueckweg } from '#lib/terminzeit.ts';
  import { invalidateAll, goto, replaceState } from '$app/navigation';
  import {
    buildCalMeta,
    byStart,
    dayKeyOf,
    dayLabel,
    dayTypeKeyOf,
    DAYTYPE_LABEL,
    DAYTYPE_DOT,
    FEIERTAG_FARBE,
    GEBURTSTAG_FARBE,
    eventColor,
    fmtTime,
    isContextDaytypeCal,
    isHolidayEvent,
    isBirthdayEvent,
    kopfTitel,
    shiftDay,
    shiftMonth,
    startOf,
    endOf,
    timeCol,
    uniqueBy,
    weekGridDays,
    AUFGABEN_KALENDER,
    istAufgabe,
    localYmd,
    monthLabel,
    isoWoche,
    minutesOfDay,
    weekStart,
  } from '#lib/cal.ts';

  let { data, form }: { data: PageData; form: ActionData } = $props();

  // `now` erst nach dem Mount → relative Labels + Jetzt-Linie laufen rein
  // client-seitig (verhindert SSR/Client-Hydration-Mismatch, da der SSR-Node
  // auf UTC läuft, der Browser auf Berlin).
  let nowMs = $state<number | null>(null);
  onMount(() => {
    nowMs = Date.now();
    const uhr = setInterval(() => {
      nowMs = Date.now();
      if (localYmd(new Date(nowMs)) !== data.today && !modalOpen && !karte) void invalidateAll();
    }, 30_000);
    return () => clearInterval(uhr);
  });

  // --- Tagesdecke -------------------------------------------------------
  // Die Aktionen laufen über `fetch` auf die Server-Actions statt über ein
  // <form>: das Ziehen endet mit einem Pointer-Ereignis, nicht mit einem Klick
  // auf einen Absendeknopf, und ein verstecktes Formular je Block wäre ein
  // Dutzend toter Elemente pro Tag. Danach `invalidateAll()`, damit die neuen
  // Zeiten vom Server kommen und nicht aus der Annahme des Browsers.
  let deckeLaeuft = $state(false);
  let deckeFehler = $state<string | null>(null);

  let rueckweg = $state<Rueckweg | null>(null);
  // Kopf-Menue „Mehr“: schliesst bei einem Klick daneben.
  let kopfMenue = $state<HTMLDetailsElement | null>(null);
  let rueckwegUhr: ReturnType<typeof setTimeout> | undefined;
  function rueckwegAnbieten(r: Rueckweg | null): void {
    clearTimeout(rueckwegUhr);
    rueckweg = r;
    if (r) rueckwegUhr = setTimeout(() => (rueckweg = null), 8000);
  }
  async function rueckgaengig(): Promise<void> {
    const r = rueckweg;
    if (!r) return;
    clearTimeout(rueckwegUhr);
    rueckweg = null;
    await deckeAktion(r.action, r.felder);
  }

  /** Termin per Ziehen verschieben: neue Zeiten an `eventVerschieben`, dann neu laden. */
  async function terminVerschieben(ev: KalenderEvent, tage: number, minuten: number, text = 'Termin verschoben') {
    const start = verschoben(ev.start_at ?? ev.start, tage, minuten);
    const end = verschoben(ev.end_at ?? ev.end, tage, minuten);
    if (!start || !end) return;
    await deckeAktion('eventVerschieben', { id: ev.id, start, end });
    if (!deckeFehler) rueckwegAnbieten(rueckwegZeit(ev, `„${ev.title}“ ${text.replace(/^Termin /, '')}`));
  }

  /** Länge an der Unterkante gezogen: nur das Ende rückt (Raster 15 min). */
  async function terminDehnen(ev: KalenderEvent, minuten: number) {
    const start = verschoben(ev.start_at ?? ev.start, 0, 0);
    const end = verschoben(ev.end_at ?? ev.end, 0, minuten);
    if (!start || !end || end <= start) return;
    await deckeAktion('eventVerschieben', { id: ev.id, start, end });
    if (!deckeFehler) rueckwegAnbieten(rueckwegZeit(ev, `„${ev.title}“ ${minuten > 0 ? 'verlängert' : 'gekürzt'}`));
  }

  async function deckeAktion(action: string, felder: Record<string, string>): Promise<Record<string, unknown> | undefined> {
    deckeLaeuft = true;
    deckeFehler = null;
    try {
      const daten = new FormData();
      for (const [schluessel, wert] of Object.entries(felder)) daten.set(schluessel, wert);
      const antwort = await fetch(`?/${action}`, { method: 'POST', body: daten });
      if (!antwort.ok) throw new Error(`Server antwortete ${antwort.status}`);
      const ergebnis = deserialize(await antwort.text());
      // SvelteKit verpackt `fail()` als type 'failure'. Ohne diese Prüfung sähe
      // ein abgelehnter Aufruf wie ein erfolgreicher aus: der Statuscode der
      // Hülle ist 200, der Fehler steckt im Rumpf.
      if (ergebnis.type === 'failure' || ergebnis.type === 'error') throw new Error('Die Änderung wurde abgelehnt.');
      await invalidateAll();
      return ergebnis.type === 'success' ? ergebnis.data : undefined;
    } catch (err) {
      deckeFehler = err instanceof Error ? err.message : String(err);
      return undefined;
    } finally {
      deckeLaeuft = false;
    }
  }

  const deckeFestschreiben = () =>
    deckeAktion('deckeFestschreiben', { datum: data.deckeTag });
  const deckeNeuOrdnen = (reihenfolge: string[]) =>
    deckeAktion('deckeNeuOrdnen', { datum: data.deckeTag, reihenfolge: reihenfolge.join(',') });
  const deckeVerwerfen = (blockId: string) =>
    deckeAktion('deckeBlockVerwerfen', { block_id: blockId });

  function deckeTagWechsel(datum: string) {
    const ziel = new URL(page.url.href);
    ziel.searchParams.set('decke', datum);
    goto(ziel, { reset: false });
  }

  const calMeta = $derived(buildCalMeta(data.calendars));
  const items = $derived(data.upcoming?.items ?? []);
  const failure = $derived(data.failures?.bff);
  const capped = $derived((data.upcoming?.items.length ?? 0) >= 200);

  // ── Termin-Editor (Modal) ─────────────────────────────────────────────
  let modalOpen = $state(false);
  let editing = $state<KalenderEvent | null>(null);
  let karte = $state<KalenderEvent | null>(null);
  let vorlage = $state<KalenderEvent | null>(null);
  let prefillDate = $state('');
  let prefillStart = $state('');
  let prefillEnd = $state('');
  let prefillTitel = $state('');
  let prefillProjekt = $state('');
  const editableCalendars = $derived(
    data.calendars.filter(
      (c) => !/^daytype-/.test(c.id) && !/^system-geburtstage/.test(c.id) && c.id !== AUFGABEN_KALENDER,
    ),
  );
  const formError = $derived(
    form && typeof form === 'object' && 'error' in form ? (form.error as string) : null,
  );

  // Der Notiz-Fehler steht getrennt vom Termin-Fehler: sonst erscheint „Bitte
  // einen Titel eingeben" aus dem Notiz-Block oben am Termin-Formular, wo
  // niemand etwas eingegeben hat.
  const notizFehler = $derived(
    form && typeof form === 'object' && 'notizFehler' in form ? String(form.notizFehler) : null,
  );
  const notizenBasis = $derived(appUrlById('notizen', page.url.host));
  const kontakteBasis = $derived(appUrlById('kontakte', page.url.host));
  const kartenBasis = $derived(appUrlById('karten', page.url.host));
  const notizenZumTermin = $derived(editing ? (data.notizenNach[notizKennung(editing)] ?? []) : []);

  // ── Feierabend heute ──
  interface FeierabendRes {
    date: string;
    cancelled: { title: string }[];
    planned: { title: string; day: string | null; start?: string }[];
  }
  let feierabendConfirm = $state(false);
  const feierabendResult: FeierabendRes | null = $derived(
    form && typeof form === 'object' && 'feierabend' in form
      ? (form as unknown as { feierabend: FeierabendRes }).feierabend
      : null,
  );

  function isEditable(ev: KalenderEvent): boolean {
    const cid = ev.calendar_id ?? '';
    if (/^daytype-/.test(cid) || /^system-geburtstage/.test(cid)) return false;
    if (istAufgabe(ev)) return false;
    return true;
  }

  const konfliktIds = $derived.by(() => {
    const menge = new Set<string>();
    for (const k of data.konflikte ?? []) {
      menge.add(k.a.id);
      menge.add(k.b.id);
    }
    return menge;
  });
  const konflikteZumTermin = $derived(
    editing ? (data.konflikte ?? []).filter((k: Konflikt) => k.a.id === editing!.id || k.b.id === editing!.id) : [],
  );

  async function konfliktVorschlag(paar: Konflikt): Promise<KonfliktVorschlag | null> {
    const daten = new FormData();
    daten.set('paar', JSON.stringify({ a: paar.a, b: paar.b }));
    const antwort = await fetch('?/konfliktVorschlag', { method: 'POST', body: daten });
    if (!antwort.ok) return null;
    // `deserialize` liest die Action-Antwort so, wie `use:enhance` es taete.
    const ergebnis = deserialize(await antwort.text());
    if (ergebnis.type !== 'success' || !ergebnis.data) return null;
    return (ergebnis.data as { vorschlag?: KonfliktVorschlag }).vorschlag ?? null;
  }

  async function konfliktWeg(weg: KonfliktWeg): Promise<void> {
    const felder: Record<string, string> = { art: weg.ziel.art, id: weg.ziel.id, aktion: weg.aktion };
    if (weg.start) felder.start = weg.start.length === 16 ? `${weg.start}:00` : weg.start;
    if (weg.ende) felder.ende = weg.ende.length === 16 ? `${weg.ende}:00` : weg.ende;
    await deckeAktion('konfliktLoesen', felder);
    if (!deckeFehler) closeModal();
  }
  function openCreate(date = '', start = '', end = '', titel = '', projekt = ''): void {
    editing = null;
    vorlage = null;
    prefillDate = date;
    prefillStart = start;
    prefillEnd = end;
    prefillTitel = titel;
    prefillProjekt = projekt;
    modalOpen = true;
  }
  // Projektzeit einplanen: heute ab der naechsten vollen Stunde, Dauer nach dem freien Budget.
  function projektzeitEinplanen(p: BudgetProjekt): void {
    const stunde = Number(new Intl.DateTimeFormat('de-DE', { hour: '2-digit', hour12: false, timeZone: 'Europe/Berlin' }).format(new Date()));
    const { start, ende } = vorschlagZeit(stunde, vorschlagMinuten(p));
    openCreate(data.today, start, ende, p.name, p.slug);
  }
  function openEdit(ev: KalenderEvent): void {
    editing = ev;
    modalOpen = true;
  }
  function closeModal(): void {
    modalOpen = false;
    editing = null;
    vorlage = null;
    prefillDate = prefillStart = prefillEnd = prefillTitel = prefillProjekt = '';
  }
  function onSelectEvent(ev: KalenderEvent): void {
    // Tagestypen (Arbeit, Schule, Urlaub, Krank) sind die Farbe des Tages, kein
    // Termin: sie fuehren weiter ins Tages-Detail. Alles andere zeigt die Karte,
    // die selbst weiss, was sich dort aendern laesst.
    if (/^daytype-(arbeit|schule|urlaub|krank)/.test(ev.calendar_id ?? '')) selectedDay = dayKeyOf(ev);
    else karte = ev;
  }
  async function schnellgriff(ev: KalenderEvent, g: Schnellgriff): Promise<void> {
    if (g.schluessel === 'kopie') {
      karte = null;
      editing = null;
      vorlage = ev;
      prefillDate = prefillStart = prefillEnd = '';
      modalOpen = true;
      return;
    }
    await terminVerschieben(ev, g.tage, g.minuten, g.schluessel === 'plus15' ? 'um 15 min verschoben' : g.schluessel === 'morgen' ? 'auf morgen verschoben' : 'eine Woche später');
    if (!deckeFehler) karte = null;
  }
  async function karteLoeschen(ev: KalenderEvent, modus: 'serie' | 'vorkommen' | 'ab_hier'): Promise<void> {
    const felder: Record<string, string> = { id: ev.id, modus };
    if (modus !== 'serie') felder.tag = ev.id.includes('::') ? ev.id.split('::')[1]!.slice(0, 10) : dayKeyOf(ev);
    const erg = await deckeAktion('eventDelete', felder);
    if (!deckeFehler) {
      karte = null;
      rueckwegAnbieten(rueckwegLoeschen(ev, erg?.korbId as number | null | undefined, modus));
    }
  }
  onMount(() => {
    const kennung = page.url.searchParams.get('termin');
    if (!kennung) return;
    const treffer = items.find((ev) => ev.id === kennung || ev.id.startsWith(`${kennung}::`));
    if (treffer) onSelectEvent(treffer);
    const ohne = new URL(page.url.href);
    ohne.searchParams.delete('termin');
    // Erst nach dem Router-Start: direkt in onMount kann replaceState werfen.
    setTimeout(() => replaceState(ohne, {}), 0);
  });
  function onCreateAt(dayKey: string, vonMin: number, bisMin: number): void {
    const uhr = (m: number) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
    const ende = bisMin >= 24 * 60 ? `${shiftDay(dayKey, 1)}T00:00` : uhr(bisMin);
    openCreate(dayKey, uhr(vonMin), ende);
  }

  // ── Ausgewählter Tag (Tages-Detail) ───────────────────────────────────
  let selectedDay = $state<string | null>(null);
  function selectDay(day: string): void {
    selectedDay = selectedDay === day ? null : day;
  }
  const selectedDayEvents = $derived(
    selectedDay
      ? items
          .filter((e) => !dayTypeKeyOf(e) && dayKeyOf(e) === selectedDay)
          .slice()
          .sort(byStart)
      : [],
  );
  const selectedDayZeit = $derived.by(() => {
    if (!selectedDay) return null;
    const heuteBrowser = nowMs === null ? data.today : localYmd(new Date(nowMs));
    if (selectedDay < heuteBrowser) return { ...tageszeit(selectedDayEvents, selectedDay), vergangen: true };
    const jetzt = selectedDay === heuteBrowser && nowMs !== null ? minutesOfDay(new Date(nowMs).toISOString()) : null;
    return { ...tageszeit(selectedDayEvents, selectedDay, jetzt), vergangen: false };
  });
  const selectedDayType = $derived.by(() => {
    if (!selectedDay) return null;
    for (const ev of items) {
      const k = dayTypeKeyOf(ev);
      if (k && dayKeyOf(ev) === selectedDay) return DAYTYPE_LABEL[k] ?? k;
    }
    return null;
  });

  // ── Agenda-Nav (Tages-Fenster + Kalenderfilter) ───────────────────────
  function agendaHref(params: { days?: number; calendar?: string }): string {
    const p = new URLSearchParams();
    p.set('view', 'list'); // Agenda ist nicht die Standard-Ansicht → immer setzen
    const days = params.days ?? data.days;
    const calendar = params.calendar ?? data.selectedCalendar;
    if (days !== 14) p.set('days', String(days));
    if (calendar) p.set('calendar', calendar);
    return `/?${p.toString()}`;
  }

  // Aufgaben und Ziele werden hier nur noch GEZAEHLT, nicht mehr verwaltet.
  // Die Aufgaben liegen im Aufgaben-Dienst; die Zahl rechnet der BFF
  // (`/api/aufgaben/faellig`, ueberfaellig plus heute). Was hier bleibt, ist der
  // Tagesbezug, den ein Kalender braucht: wie viel steht heute an.
  const heuteFaellig = $derived(data.heuteFaellig ?? 0);
  const offeneZiele = $derived((data.goals ?? []).filter((g) => g.status !== 'achieved').length);
  const aufgabenBasis = $derived(appUrlById('aufgaben', page.url.host));

  const kopf = $derived(
    kopfTitel(data.view, { month: data.month, week: data.week, days: data.days, jahr: data.jahr }, data.today),
  );
  const weekDays = $derived(weekGridDays(data.week));

  // Legende: echte Kalender (ohne Tagestyp-Kontext) mit aufgelöster Farbe.
  const legendCals = $derived(
    data.calendars
      .filter((c) => !isContextDaytypeCal(c.id))
      .map((c) => ({
        name: calMeta.get(c.id)?.name ?? c.id,
        color: /^daytype-feiertag-/.test(c.id)
          ? FEIERTAG_FARBE
          : /^system-geburtstage/.test(c.id)
            ? GEBURTSTAG_FARBE
            : (calMeta.get(c.id)?.color ?? '#8a8aa0'),
      })),
  );
  const daytypeLegend = [
    { label: 'Arbeit', color: DAYTYPE_DOT.arbeit },
    { label: 'Schule', color: DAYTYPE_DOT.schule },
    { label: 'Urlaub', color: DAYTYPE_DOT.urlaub },
    { label: 'Krank', color: DAYTYPE_DOT.krank },
  ];

  // Zeit-Statistik (v1): Summe der getimten Termine je Kalender im aktuell
  // geladenen Zeitraum (Tagestyp-Kontext + ganztägige ausgenommen). Zeigt, wofür
  // die verplante Zeit draufgeht: erste Ausbaustufe „Statistiken über meine Zeit".
  const timeStats = $derived.by(() => {
    const mins = new Map<string, number>();
    for (const ev of items) {
      if (dayTypeKeyOf(ev) || ev.all_day || istAufgabe(ev) || !imZeitraum(dayKeyOf(ev))) continue;
      const s = Date.parse(startOf(ev));
      const e = Date.parse(endOf(ev));
      if (Number.isNaN(s) || Number.isNaN(e) || e <= s) continue;
      const cid = ev.calendar_id ?? '?';
      mins.set(cid, (mins.get(cid) ?? 0) + (e - s) / 60000);
    }
    const rows = [...mins.entries()]
      .map(([cid, m]) => ({
        name: calMeta.get(cid)?.name ?? 'Sonstige',
        color: calMeta.get(cid)?.color ?? '#8a8aa0',
        min: m,
      }))
      .sort((a, b) => b.min - a.min);
    const total = rows.reduce((n, r) => n + r.min, 0);
    const max = rows.length ? rows[0]!.min : 0;
    return { rows, total, max };
  });
  const fmtH = (min: number): string =>
    min >= 60 ? `${Math.round((min / 60) * 10) / 10} h` : `${Math.round(min)} min`;
  function imZeitraum(tag: string): boolean {
    if (data.view === 'week') return weekDays.includes(tag);
    if (data.view === 'month') return tag.slice(0, 7) === data.month;
    return true;
  }
  // Der angesehene Zeitraum, nicht der laufende: „diese Woche“ stand auch an jeder anderen.
  const rangeLabel = $derived(
    data.view === 'week'
      ? weekDays.includes(data.today) ? 'diese Woche' : `KW ${isoWoche(weekDays[0]!)}`
      : data.view === 'month'
        ? data.month === data.today.slice(0, 7) ? 'dieser Monat' : monthLabel(data.month)
        : `nächste ${data.days} Tage`,
  );
</script>

<svelte:document
  onclick={(e) => {
    if (kopfMenue?.open && !kopfMenue.contains(e.target as Node)) kopfMenue.open = false;
  }}
/>
<!-- Strg+Z (Mac: Cmd+Z) nimmt die letzte Aenderung zurueck, solange die Leiste
     steht; Escape schliesst sie. In Eingabefeldern bleibt Strg+Z beim Feld. -->
<svelte:window
  onkeydown={(e) => {
    if (!rueckweg || modalOpen || karte) return;
    const ziel = e.target as HTMLElement | null;
    if (ziel?.closest('input, textarea, select, [contenteditable="true"]')) return;
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === 'z') {
      e.preventDefault();
      void rueckgaengig();
    } else if (e.key === 'Escape') {
      clearTimeout(rueckwegUhr);
      rueckweg = null;
    }
  }}
/>

<section class="space-y-6">
  <!-- Kopf -->
  <header class="space-y-3">
    <div class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <p class="font-mono text-xs uppercase tracking-widest text-muted">Saganta · Kalender</p>
        <h1 class="font-display text-4xl leading-tight">{kopf.titel}</h1>
        {#if kopf.untertitel}
          <p class="mt-0.5 text-sm text-muted">{kopf.untertitel}</p>
        {/if}
      </div>
      <!-- Bricht am Handy um: die vier Elemente brauchen gut 420 px, und ohne
           flex-wrap lief die ganze Seite 50 px seitlich ueber (Sichtprobe 08.11.). -->
      <div class="flex w-full flex-wrap items-center gap-2 sm:w-auto">
        <!-- Suche ueber Termine, Aufgaben, Ziele, Kontakte seit 2026-11-08. -->
        <form method="GET" action="/suche" role="search" class="basis-full sm:basis-auto">
          <input
            type="search"
            name="q"
            maxlength="100"
            placeholder="Suchen"
            aria-label="Im Kalender suchen"
            class="w-full rounded-lg border border-border-stark bg-surface px-3 py-2 text-sm text-text sm:w-44"
          />
        </form>
        <!-- Seltene Ziele (Orte, Papierkorb, Urlaub & Zeit) in einem Menue statt drei
             gleich lauter Knoepfe neben „+ Termin“; der Kopf bleibt ruhig. -->
        <details class="relative" bind:this={kopfMenue}>
          <summary
            class="flex cursor-pointer list-none items-center gap-1.5 rounded-lg border border-border-stark px-3 py-2 text-sm text-muted hover:text-text"
            aria-label="Weitere Seiten"
            >Mehr <Icon name="chevron-down" size={14} /></summary
          >
          <div
            class="absolute right-0 z-30 mt-1 w-44 overflow-hidden rounded-lg border border-border-stark bg-surface py-1 shadow-lg"
          >
            <!-- Assistent (Chat) seit 2026-12-20, wie das Blatt in der App. -->
            <a href="/assistent" class="block px-3 py-2 text-sm text-muted hover:bg-white/5 hover:text-text">Assistent</a>
            <!-- Orte (Zuhause, Arbeit) seit 2026-11-01: daraus entstehen die Wege. -->
            <a href="/orte" class="block px-3 py-2 text-sm text-muted hover:bg-white/5 hover:text-text">Orte</a>
            <!-- Urlaubskonto und Zeitkonto seit 2026-11-07. -->
            <a href="/konten" class="block px-3 py-2 text-sm text-muted hover:bg-white/5 hover:text-text">Urlaub & Zeit</a>
            <!-- Papierkorb seit 2026-11-21: Gelöschtes 30 Tage zurückholbar. -->
            <a href="/papierkorb" class="block px-3 py-2 text-sm text-muted hover:bg-white/5 hover:text-text">Papierkorb</a>
          </div>
        </details>
        <button
          type="button"
          onclick={() => openCreate(data.today)}
          class="rounded-lg bg-accent-500 px-4 py-2 text-sm font-medium text-accent-ink hover:bg-accent-400"
          >+ Termin</button
        >
      </div>
    </div>

    <!-- Ansichts-Umschalter + Navigation -->
    <div class="flex flex-wrap items-center gap-2">
      <div class="inline-flex rounded-lg border border-border p-0.5">
        <a
          href="/?view=year&jahr={data.month.slice(0, 4)}"
          class="rounded-md px-3 py-1 text-sm {data.view === 'year'
            ? 'bg-accent-500/15 text-akzent'
            : 'text-muted hover:text-text'}">Jahr</a
        >
        <a
          href="/?view=month&month={data.view === 'year' && data.jahr !== Number(data.today.slice(0, 4)) ? `${data.jahr}-01` : data.month}"
          class="rounded-md px-3 py-1 text-sm {data.view === 'month'
            ? 'bg-accent-500/15 text-akzent'
            : 'text-muted hover:text-text'}">Monat</a
        >
        <a
          href="/?view=week&week={data.week}"
          class="rounded-md px-3 py-1 text-sm {data.view === 'week'
            ? 'bg-accent-500/15 text-akzent'
            : 'text-muted hover:text-text'}">Woche</a
        >
        <a
          href="/?view=list"
          class="rounded-md px-3 py-1 text-sm {data.view === 'list'
            ? 'bg-accent-500/15 text-akzent'
            : 'text-muted hover:text-text'}">Agenda</a
        >
      </div>

      {#if data.view === 'year'}
        <span class="mx-1 hidden h-5 w-px bg-border sm:block"></span>
        <div class="flex items-center gap-2">
          <a
            href="/?view=year&jahr={data.jahr - 1}"
            class="grid size-10 place-items-center rounded-md border border-border text-muted hover:text-text sm:size-8"
            aria-label="Vorheriges Jahr"><Icon name="chevron-left" size={18} /></a
          >
          <a
            href="/?view=year"
            aria-current={data.jahr === Number(data.today.slice(0, 4)) ? 'date' : undefined}
            class="rounded-md border px-3 py-1.5 text-sm {data.jahr === Number(data.today.slice(0, 4))
              ? 'border-border text-muted/60 hover:text-text'
              : 'border-accent-500/60 text-akzent hover:bg-accent-500/10'}">Heute</a
          >
          <a
            href="/?view=year&jahr={data.jahr + 1}"
            class="grid size-10 place-items-center rounded-md border border-border text-muted hover:text-text sm:size-8"
            aria-label="Nächstes Jahr"><Icon name="chevron-right" size={18} /></a
          >
        </div>
      {:else if data.view === 'month'}
        <span class="mx-1 hidden h-5 w-px bg-border sm:block"></span>
        <div class="flex items-center gap-2">
          <a
            href="/?view=month&month={shiftMonth(data.month, -1)}"
            class="grid size-10 place-items-center rounded-md border border-border text-muted hover:text-text sm:size-8"
            aria-label="Vorheriger Monat"><Icon name="chevron-left" size={18} /></a
          >
          <a
            href="/?view=month"
            aria-current={data.month === data.today.slice(0, 7) ? 'date' : undefined}
            class="rounded-md border px-3 py-1.5 text-sm {data.month === data.today.slice(0, 7)
              ? 'border-border text-muted/60 hover:text-text'
              : 'border-accent-500/60 text-akzent hover:bg-accent-500/10'}">Heute</a
          >
          <a
            href="/?view=month&month={shiftMonth(data.month, 1)}"
            class="grid size-10 place-items-center rounded-md border border-border text-muted hover:text-text sm:size-8"
            aria-label="Nächster Monat"><Icon name="chevron-right" size={18} /></a
          >
        </div>
      {:else if data.view === 'week'}
        <span class="mx-1 hidden h-5 w-px bg-border sm:block"></span>
        <div class="flex items-center gap-2">
          <a
            href="/?view=week&week={shiftDay(data.week, -7)}"
            class="grid size-10 place-items-center rounded-md border border-border text-muted hover:text-text sm:size-8"
            aria-label="Vorherige Woche"><Icon name="chevron-left" size={18} /></a
          >
          <a
            href="/?view=week"
            aria-current={weekStart(data.week) === weekStart(data.today) ? 'date' : undefined}
            class="rounded-md border px-3 py-1.5 text-sm {weekStart(data.week) === weekStart(data.today)
              ? 'border-border text-muted/60 hover:text-text'
              : 'border-accent-500/60 text-akzent hover:bg-accent-500/10'}">Heute</a
          >
          <a
            href="/?view=week&week={shiftDay(data.week, 7)}"
            class="grid size-10 place-items-center rounded-md border border-border text-muted hover:text-text sm:size-8"
            aria-label="Nächste Woche"><Icon name="chevron-right" size={18} /></a
          >
        </div>
      {:else}
        <span class="mx-1 hidden h-5 w-px bg-border sm:block"></span>
        {#each data.allowedDays as n (n)}
          <a
            href={agendaHref({ days: n })}
            class="rounded-md border px-3 py-1.5 text-sm {data.days === n
              ? 'border-accent-500 text-akzent'
              : 'border-border text-muted hover:text-text'}">{n} Tage</a
          >
        {/each}
      {/if}
    </div>

    <!-- Kalenderfilter (nur Agenda) -->
    {#if data.view === 'list' && data.calendars.length > 0}
      <div class="flex flex-wrap items-center gap-1.5 text-sm">
        <a
          href={agendaHref({ calendar: '' })}
          class="rounded-full border px-3 py-1 {!data.selectedCalendar
            ? 'border-accent-500 text-akzent'
            : 'border-border text-muted hover:text-text'}">Alle</a
        >
        {#each uniqueBy( data.calendars.filter((c) => !isContextDaytypeCal(c.id)), (c) => c.id ) as c (c.id)}
          {const meta = $derived(calMeta.get(c.id))}
          <a
            href={agendaHref({ calendar: c.id })}
            class="inline-flex items-center gap-1.5 rounded-full border px-3 py-1 {data.selectedCalendar ===
            c.id
              ? 'border-accent-500 text-akzent'
              : 'border-border text-muted hover:text-text'}"
          >
            <span class="h-2 w-2 shrink-0 rounded-full" style="background-color:{meta?.color}"></span>
            {meta?.name}
          </a>
        {/each}
      </div>
    {/if}
  </header>

  {#if failure}
    <FehlerZustand ursache="Der Kalender-Dienst ist gerade nicht erreichbar." />
  {/if}

  <!-- Kalender (Hauptfläche) + Tages-Sidebar -->
  <div class="grid gap-6 lg:grid-cols-[minmax(0,1fr)_19rem]">
    <div class="min-w-0 space-y-4">
      {#if data.view === 'year'}
        <YearGrid jahr={data.jahr} today={data.today} events={items} {selectedDay} onSelectDay={selectDay} />
      {:else if data.view === 'month'}
        <MonthGrid
          month={data.month}
          today={data.today}
          events={items}
          {calMeta}
          {selectedDay}
          onSelectDay={selectDay}
          {onSelectEvent}
          projektNamen={data.projektNamen}
          onNeuAmTag={(tag) => {
            selectedDay = tag;
            openCreate(tag);
          }}
        />
      {:else if data.view === 'week'}
        {#if data.wochenbudget && data.wochenbudget.projekte.length > 0 && weekDays.includes(data.today)}
          <div class="mb-3"><ProjektzeitWoche budget={data.wochenbudget} onEinplanen={projektzeitEinplanen} /></div>
        {/if}
        <div class="overflow-x-auto">
          <div class="min-w-[44rem]">
            <WeekGrid
              days={weekDays}
              today={data.today}
              events={items}
              {calMeta}
              {nowMs}
              {onSelectEvent}
              {onCreateAt}
              onMoveEvent={(ev, tage, minuten) => terminVerschieben(ev, tage, minuten)}
              onResizeEvent={terminDehnen}
              {konfliktIds}
              projektNamen={data.projektNamen}
              ist={data.istBloecke}
            />
          </div>
        </div>
      {:else}
        <AgendaList
          {items}
          von={data.today}
          bis={shiftDay(data.today, data.days - 1)}
          onLoeschen={karteLoeschen}
          selectedCalendar={data.selectedCalendar}
          {calMeta}
          {nowMs}
          onEdit={onSelectEvent}
          projektNamen={data.projektNamen}
        />
        {#if capped && !failure}
          <p class="text-center text-xs text-muted">
            Auf die nächsten 200 Termine begrenzt, im Zeitraum könnten weitere liegen.
          </p>
        {/if}
      {/if}
    </div>

    <!-- Sidebar, nach Aufmerksamkeit sortiert (Owner-Wahl 13.11.): gewählter Tag →
         Jetzt dran → Tagesdecke → Gewohnheiten → Dein Tag → Erfassen → „Mehr". -->
    <aside class="space-y-5">
      <!-- Tages-Detail: unmittelbare Reaktion auf einen Tages-Klick → ganz oben,
           damit die Auswahl nicht unter dem Anker-Block verschwindet. -->
      {#if selectedDay}
        <section class="rounded-xl border border-accent-500/30 bg-accent-500/[0.04] p-4">
          <div class="mb-2 flex items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <h2 class="font-display text-lg">{dayLabel(selectedDay, nowMs)}</h2>
              {#if selectedDayType}
                <span class="rounded-full border border-border px-2 py-0.5 text-xs text-muted"
                  >{selectedDayType}</span
                >
              {/if}
            </div>
            <button
              type="button"
              onclick={() => (selectedDay = null)}
              class="text-muted hover:text-text"
              aria-label="Schließen"><Icon name="x" size={16} /></button
            >
          </div>
          {#if selectedDayZeit && selectedDayEvents.length > 0}
            <p class="mb-2 text-xs text-muted">
              {dauerKurzText(selectedDayZeit.verplant)} verplant{#if !selectedDayZeit.vergangen}
                · {dauerKurzText(selectedDayZeit.frei)} frei bis 21 Uhr{/if}
            </p>
          {/if}
          {#if selectedDayEvents.length === 0}
            <LeerZustand kompakt text="Keine Termine." />
          {:else}
            <ul class="space-y-1.5">
              {#each uniqueBy(selectedDayEvents, (e) => e.id) as ev (ev.id)}
                <li>
                  <button
                    type="button"
                    onclick={() => onSelectEvent(ev)}
                    class="flex w-full items-start gap-2 rounded-lg border border-border bg-surface-2/60 px-2.5 py-2 text-left hover:border-border/80"
                  >
                    <span
                      class="mt-1 h-2 w-2 shrink-0 rounded-full"
                      style="background-color:{eventColor(ev, calMeta)}"
                    ></span>
                    <span class="min-w-0 flex-1">
                      <span class="flex items-center gap-1.5 truncate text-sm font-medium">
                        {#if isBirthdayEvent(ev)}<Icon name="cake" size={13} />{/if}{ev.title}
                      </span>
                      <span class="block text-xs text-muted">{timeCol(ev)}</span>
                      {#if ev.projekt}
                        <span class="mt-1 block"><ProjektMarke slug={ev.projekt} name={data.projektNamen[ev.projekt]} /></span>
                      {/if}
                    </span>
                  </button>
                </li>
              {/each}
            </ul>
          {/if}
          <button
            type="button"
            onclick={() => openCreate(selectedDay ?? data.today)}
            class="mt-3 w-full rounded-lg border border-accent-500/60 px-3 py-1.5 text-sm text-akzent hover:bg-accent-500/10"
            >+ Termin an diesem Tag</button
          >
          {#if rueckblickMoeglich(selectedDay, data.today)}
            <RueckblickKarte tag={selectedDay} />
          {/if}
        </section>
      {/if}

      <!-- Zeit von Hand (seit 2026-11-08): laufender Timer und was gerade dran
           ist. Ganz oben, weil ein laufender Timer sonst unbemerkt weiterzählt. -->
      <Anwesenheit frage={data.anwesenheitsFrage} getan={(form as { anwesenheitGetan?: string[] } | null)?.anwesenheitGetan ?? []} />
      <Rueckfragen fragen={data.rueckfragen} heute={data.today} />

      <JetztDran
        timer={data.zeitTimer}
        belege={data.zeitBelege}
        termine={data.termineHeute}
        sitzungen={data.habitSessions}
        gewohnheiten={data.habitProgress}
        fehler={data.zeitFehler}
      />


      <!-- Die Tagesdecke: der wache Tag lückenlos, Erholung eingeschlossen.
           Direkt unter „Jetzt dran": nicht „was steht an", sondern „wo geht
           der Tag hin". -->
      <Tagesdecke
        decke={data.tagesdecke}
        beschaeftigt={deckeLaeuft}
        onFestschreiben={deckeFestschreiben}
        onNeuOrdnen={deckeNeuOrdnen}
        onVerwerfen={deckeVerwerfen}
        onTagWechsel={deckeTagWechsel}
      />
      {#if deckeFehler}
        <p class="rounded-lg border border-fehler/40 bg-fehler/10 px-3 py-2 text-xs text-fehler">
          {deckeFehler}
        </p>
      {/if}

      <!-- Gewohnheiten: Wochenfortschritt + die Sitzungen, die der Scheduler
           selbst geplant hat. Weit oben, weil ein offener Vorschlag eine
           Antwort braucht, bevor seine Zeit verstreicht. -->
      <Gewohnheiten fortschritt={data.habitProgress} sitzungen={data.habitSessions} heute={data.today} />

      <!-- Dein Tag (adaptiver Sekretär): Check-in und Tagesbild. -->
      <SekretaerHeute assistant={data.assistant} today={data.today} {aufgabenBasis} />

      <QuickCapture prefill={data.prefillCapture} prefillDate={data.prefillDate} {form} />

      <!-- Seltenes und Rueckblick (Owner-Wahl 13.11.: Seitenleiste ausduennen):
           Feierabend, Einblicke und Legende liegen eingeklappt unter „Mehr". -->
      <details class="group/mehr rounded-xl border border-border bg-surface-2/20">
        <summary class="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3">
          <h3 class="font-mono text-xs uppercase tracking-wider text-muted">Mehr</h3>
          <Icon
            name="chevron-down"
            size={16}
            class="shrink-0 text-muted transition-transform duration-200 group-open/mehr:rotate-180"
          />
        </summary>
        <div class="space-y-5 border-t border-border px-3 py-3">
          <!-- Feierabend heute: seltene Tages-Aktion: im Ruhezustand nur ein Knopf
               (keine permanente Card), expandiert erst bei Bestätigung/Ergebnis. -->
          <section>
            {#if feierabendResult}
              <div class="space-y-2 rounded-xl border border-border bg-surface-2/40 p-4">
                <p class="flex items-center gap-2 text-sm">
                  <Icon name="moon" size={15} /> Feierabend: {feierabendResult.cancelled.length}
                  {feierabendResult.cancelled.length === 1 ? 'Termin' : 'Termine'} abgesagt.
                </p>
                {#if feierabendResult.planned.length > 0}
                  <ul class="space-y-1 text-xs text-muted">
                    {#each feierabendResult.planned as p (p.title + (p.day ?? ''))}
                      <li>
                        {p.title}
                        {#if p.day}
                          → {dayLabel(p.day, nowMs)}{#if p.start}, {fmtTime(p.start)}{/if}
                        {:else}
                          → kein freier Slot gefunden
                        {/if}
                      </li>
                    {/each}
                  </ul>
                {/if}
                <p class="text-xs text-muted">Genieß den Feierabend.</p>
              </div>
            {:else if feierabendConfirm}
              <div class="rounded-xl border border-border bg-surface-2/40 p-4">
                <p class="mb-3 text-sm text-muted">
                  Heute Feierabend? Die noch offene Routine wird abgesagt und in die nächsten Tage verschoben.
                </p>
                <div class="flex gap-2">
                  <form
                    method="POST"
                    action="?/feierabend"
                    use:enhance={() =>
                      async ({ update }) => {
                        await update();
                        feierabendConfirm = false;
                      }}
                  >
                    <button
                      type="submit"
                      class="rounded-lg bg-accent-500 px-4 py-1.5 text-sm font-medium text-accent-ink hover:bg-accent-400"
                      >Ja, Feierabend</button
                    >
                  </form>
                  <button
                    type="button"
                    onclick={() => (feierabendConfirm = false)}
                    class="rounded-lg border border-border px-4 py-1.5 text-sm text-muted hover:text-text"
                    >Abbrechen</button
                  >
                </div>
              </div>
            {:else}
              <button
                type="button"
                onclick={() => (feierabendConfirm = true)}
                class="flex w-full items-center justify-center gap-2 rounded-lg border border-border px-4 py-2 text-sm text-muted hover:border-accent-500/60 hover:text-text"
                ><Icon name="moon" size={15} /> Feierabend heute</button
              >
            {/if}
          </section>

          <!-- Einblicke: Reflexion (was Saganta gelernt hat + Zeit-Verteilung) in
               einer Gruppe, einklappbar: sekundär, soll nicht permanent Reize ziehen. -->
          {#if (data.insights?.length ?? 0) > 0 || timeStats.rows.length > 0 || (data.reviewable?.length ?? 0) > 0}
            <details class="group rounded-xl border border-border bg-surface-2/40" open>
              <summary
                class="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3"
              >
                <h3 class="font-mono text-xs uppercase tracking-wider text-muted">Einblicke</h3>
                <Icon
                  name="chevron-down"
                  size={16}
                  class="shrink-0 text-muted transition-transform duration-200 group-open:rotate-180"
                />
              </summary>
              <div class="space-y-5 border-t border-border px-4 py-4">
                <!-- „Wie lief's?" lag bis 2026-09-13 mitten im Tagesblock und zog
                     dort Aufmerksamkeit fuer eine Frage, die den vergangenen Tag
                     betrifft. Hier steht sie neben dem, was daraus entsteht. -->
                {#if (data.reviewable?.length ?? 0) > 0}
                  <div class="space-y-2">
                    <h4 class="font-mono text-xs uppercase tracking-wider text-muted">
                      Wie lief's? ({data.reviewable.length})
                    </h4>
                    <ul class="space-y-2">
                      {#each data.reviewable.slice(0, 5) as a (a.instance_id)}
                        <AktivitaetsFeedback activity={a} />
                      {/each}
                    </ul>
                    {#if data.reviewable.length > 5}
                      <p class="text-xs text-muted">
                        +{data.reviewable.length - 5} ältere warten noch auf eine Rückmeldung.
                      </p>
                    {/if}
                  </div>
                {/if}

                <AktivitaetsInsights insights={data.insights} bare />

                {#if timeStats.rows.length > 0}
                  <div>
                    <div class="mb-3 flex items-baseline justify-between">
                      <h4 class="font-mono text-xs uppercase tracking-wider text-muted">Zeit-Verteilung</h4>
                      <span class="text-xs text-muted">{rangeLabel} · {fmtH(timeStats.total)}</span>
                    </div>
                    <div class="space-y-2">
                      {#each timeStats.rows as r (r.name)}
                        <div class="space-y-1">
                          <div class="flex items-center justify-between text-xs">
                            <span class="flex items-center gap-1.5 text-muted">
                              <span class="h-2 w-2 rounded-full" style="background-color:{r.color}"></span>
                              {r.name}
                            </span>
                            <span class="text-muted">{fmtH(r.min)}</span>
                          </div>
                          <div class="h-1.5 overflow-hidden rounded-full bg-white/10">
                            <div
                              class="h-full rounded-full"
                              style="width:{timeStats.max ? (r.min / timeStats.max) * 100 : 0}%; background-color:{r.color}"
                            ></div>
                          </div>
                        </div>
                      {/each}
                    </div>
                  </div>
                {/if}
              </div>
            </details>
          {/if}

          <!-- Legende: reine Referenz, einklappbar (im Ruhezustand zu). -->
          {#if legendCals.length > 0}
            <details class="group rounded-xl border border-border bg-surface-2/40">
              <summary
                class="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3"
              >
                <h3 class="font-mono text-xs uppercase tracking-wider text-muted">Legende</h3>
                <Icon
                  name="chevron-down"
                  size={16}
                  class="shrink-0 text-muted transition-transform duration-200 group-open:rotate-180"
                />
              </summary>
              <div class="border-t border-border px-4 py-4">
                <div class="grid grid-cols-2 gap-x-3 gap-y-1.5">
                  {#each legendCals as c (c.name)}
                    <div class="flex items-center gap-2 text-xs">
                      <span class="h-2.5 w-2.5 shrink-0 rounded-full" style="background-color:{c.color}"></span>
                      <span class="truncate text-muted">{c.name}</span>
                    </div>
                  {/each}
                </div>
                <div class="mt-3 flex flex-wrap gap-x-3 gap-y-1 border-t border-border pt-2.5">
                  {#each daytypeLegend as d (d.label)}
                    <div class="flex items-center gap-1.5 text-xs">
                      <span class="h-2 w-2 shrink-0 rounded-[3px]" style="background-color:{d.color}"></span>
                      <span class="text-muted">{d.label}</span>
                    </div>
                  {/each}
                </div>
              </div>
            </details>
          {/if}
        </div>
      </details>
    </aside>
  </div>

  <!-- Aufgaben und Ziele: nur noch der Verweis.
       Hier standen bis 2026-09-13 zwei vollbreite Karten mit je einer Liste
       und einem Anlege-Formular (Prioritaet, Datum, Loeschen je Zeile). Sie
       waren der groesste Einzelblock der Seite und hatten mit dem Kalender
       nichts zu tun: es sind dieselben Daten, die jetzt die Aufgaben-App
       fuehrt, dort mit Filtern, Projektbezug, Notiz-Verknuepfung und
       Tagesplanung. Zwei Oberflaechen auf denselben Bestand hiesse, jede
       Aenderung zweimal zu bauen und irgendwann eine davon zu vergessen. -->
  <a
    href="{aufgabenBasis}/"
    class="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-xl border border-border bg-surface-2/40 px-4 py-3 text-sm transition-colors duration-fast ease-saganta hover:border-accent-500/50"
  >
    <span class="flex items-center gap-2 font-medium">
      <span class="text-muted"><Icon name="list-todo" size={16} /></span> Aufgaben
    </span>
    <span class="text-muted">
      {#if heuteFaellig > 0}
        {heuteFaellig} heute fällig
      {:else}
        heute nichts fällig
      {/if}
      {#if offeneZiele > 0}
        · {offeneZiele} {offeneZiele === 1 ? 'Tagesziel' : 'Tagesziele'}
      {/if}
    </span>
    <span class="flex-1"></span>
    <span class="flex items-center gap-1 text-xs text-muted">
      Öffnen <Icon name="arrow-right" size={13} />
    </span>
  </a>

  <EventModal
    open={modalOpen}
    {editing}
    {editableCalendars}
    defaultDate={data.today}
    {prefillDate}
    {prefillStart}
    {prefillEnd}
    {formError}
    notizen={notizenZumTermin}
    {notizenBasis}
    notizenStumm={data.notizenStumm}
    {notizFehler}
    konflikte={konflikteZumTermin}
    onVorschlag={konfliktVorschlag}
    onWeg={konfliktWeg}
    projektZeilen={data.projektZeilen}
    projektNamen={data.projektNamen}
    {vorlage}
    {prefillTitel}
    {prefillProjekt}
    onGeloescht={(ev, korbId, modus) => rueckwegAnbieten(rueckwegLoeschen(ev, korbId, modus))}
    onClose={closeModal}
  />
  {#if karte}
    {const k = $derived(karte)}
    <TerminKarte
      ev={k}
      heute={data.today}
      kalenderName={calMeta.get(k.calendar_id ?? '')?.name ?? ''}
      farbe={eventColor(k, calMeta)}
      projektName={k.projekt ? (data.projektNamen?.[k.projekt] ?? k.projekt) : null}
      notizen={data.notizenNach[notizKennung(k)] ?? []}
      kontakte={data.kontakteNach?.[notizKennung(k)] ?? []}
      {kontakteBasis}
      {kartenBasis}
      {notizenBasis}
      notizenStumm={data.notizenStumm}
      {notizFehler}
      laeuft={deckeLaeuft}
      onSchnellgriff={(g) => schnellgriff(k, g)}
      onBearbeiten={() => {
        karte = null;
        openEdit(k);
      }}
      onLoeschen={(modus) => karteLoeschen(k, modus)}
      onClose={() => (karte = null)}
    />
  {/if}
  {#if rueckweg}
    <div
      class="fixed inset-x-0 bottom-4 z-[60] mx-auto flex w-fit max-w-[calc(100%-2rem)] items-center gap-3 rounded-xl border border-border-stark bg-surface-2 px-4 py-2.5 text-sm shadow-2xl"
      role="status"
    >
      <span class="truncate text-text">{rueckweg.text}</span>
      <button
        type="button"
        onclick={rueckgaengig}
        disabled={deckeLaeuft}
        class="min-h-9 shrink-0 rounded-lg px-3 font-medium text-akzent hover:bg-white/5 disabled:opacity-50"
        >Rückgängig</button
      >
      <span class="hidden shrink-0 font-mono text-xs text-muted [@media(hover:hover)]:inline">Strg+Z</span>
    </div>
  {/if}
</section>
