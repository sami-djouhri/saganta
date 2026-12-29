<script lang="ts">
  import { enhance } from '$app/forms';
  import { invalidateAll } from '$app/navigation';
  import { page } from '$app/state';
  import { Button, FehlerZustand, Icon, LeerZustand, NotizenBlock, appUrlById, projektUrl } from '@saganta/ui';
  import KontaktFormular from '#lib/components/KontaktFormular.svelte';
  import Profilbild from '#lib/components/Profilbild.svelte';
  import { anzeigeName, datumLang, gruppenStil, telAdresse } from '#lib/anzeige.ts';
  import { ADRESS_ARTEN, MAIL_ARTEN, TELEFON_ARTEN, gegenrichtung } from '#lib/mehrfach.ts';
  import { ansicht } from '#lib/sicht/kontakt.ts';
  import { verschluesseltSpeichern } from '#lib/sicht/speichern.ts';
  import { tresor } from '#lib/sicht/tresor.svelte.ts';
  import type { ActionData, PageData } from './$types';

  let { data, form }: { data: PageData; form: ActionData } = $props();

  $effect(() => {
    if (tresor.offen && data.kontakt.chiffre) void tresor.oeffnen(data.kontakt.chiffre);
  });
  const k = $derived(ansicht(data.kontakt, data.kontakt.chiffre ? tresor.klar[data.kontakt.chiffre] : null));
  $effect(() => {
    if (!tresor.offen) return;
    for (const a of data.alle) if (a.chiffre) void tresor.oeffnen(a.chiffre);
  });
  const alle = $derived(data.alle.map((a) => ansicht(a, a.chiffre ? tresor.klar[a.chiffre] : null)));
  const andere = $derived(alle.filter((a) => !a.gesperrt).map((a) => ({ id: a.id, name: anzeigeName(a) })));
  const namen = $derived(new Map(alle.filter((a) => !a.gesperrt).map((a) => [a.id, anzeigeName(a)])));
  const zurueck = $derived(gegenrichtung(k.id, alle));
  const telArt = (a: string) => TELEFON_ARTEN[a as keyof typeof TELEFON_ARTEN] ?? 'Telefon';
  const mailArt = (a: string) => MAIL_ARTEN[a as keyof typeof MAIL_ARTEN] ?? 'E-Mail';
  const adrArt = (a: string) => ADRESS_ARTEN[a as keyof typeof ADRESS_ARTEN] ?? 'Adresse';
  const knopf = 'inline-flex items-center gap-1.5 rounded-md border border-border-stark px-3 py-1.5 text-sm hover:bg-surface-2';
  // Andere Apps sehen den Namen eines verschluesselten Kontakts nicht; die
  // Beschriftung einer Notiz-Verknuepfung bleibt deshalb neutral.
  const notizLabel = $derived(data.kontakt.privat ? 'Kontakt (privat)' : k.name);
  let gespeichert = $state(false);

  async function speichern(fd: FormData): Promise<string | null> {
    try {
      await verschluesseltSpeichern(fd, k);
      gespeichert = true;
      await invalidateAll();
      return null;
    } catch (e) {
      return e instanceof Error ? e.message : 'Speichern fehlgeschlagen.';
    }
  }
  const notizenBasis = $derived(appUrlById('notizen', page.url.host));
  const kalenderBasis = $derived(appUrlById('calendar', page.url.host));

  function wocheVon(start: string | null): string {
    return start && /^\d{4}-\d{2}-\d{2}/.test(start) ? start.slice(0, 10) : '';
  }
  function zeitKurz(start: string | null): string {
    if (!start) return '';
    const datum = datumLang(start.slice(0, 10));
    const uhr = /T(\d{2}:\d{2})/.exec(start)?.[1];
    return uhr && uhr !== '00:00' ? `${datum}, ${uhr}` : datum;
  }

  const STATUS_TEXT: Record<string, string> = {
    idea: 'Idee',
    planned: 'geplant',
    frozen: 'eingefroren',
    shutdown_candidate: 'vor dem Ende',
    shutdown: 'beendet',
    archived: 'archiviert',
  };

  const fehlermeldung = $derived(form && 'fehler' in form ? String(form.fehler) : null);
  const notizFehler = $derived(form && 'notizFehler' in form ? String(form.notizFehler) : null);
</script>

<svelte:head><title>{k.gesperrt ? 'Kontakt' : anzeigeName(k)} · Kontakte</title></svelte:head>

<div class="max-w-2xl space-y-6">
  <header class="space-y-3">
    <a href="/" class="text-sm text-muted hover:text-text">← Kontakte</a>
    <div class="flex items-center gap-4">
      <Profilbild
        id={k.id}
        name={k.name}
        gruppe={k.gruppe}
        gesperrt={k.gesperrt}
        privat={data.kontakt.privat}
        bildStand={data.kontakt.bild_stand}
        geaendert={() => void invalidateAll()}
      />
      <div class="min-w-0">
        <h1 class="truncate font-display text-3xl leading-tight">{anzeigeName(k)}</h1>
        {#if k.gruppe}
          <span class="mt-1 inline-block rounded-full border px-2 py-0.5 text-xs" style={gruppenStil(k.gruppe)}>{k.gruppe}</span>
        {/if}
      </div>
    </div>
    <div class="flex flex-wrap gap-2">
      {#each k.telefone as t, i (i)}
        <a href={telAdresse(t.wert)} class={knopf} title={t.wert}>
          <Icon name="smartphone" size={15} /> {k.telefone.length > 1 ? telArt(t.art) : 'Anrufen'}
        </a>
      {/each}
      {#each k.emails as m, i (i)}
        <a href="mailto:{m.wert}" class={knopf} title={m.wert}>
          <Icon name="mail" size={15} /> {k.emails.length > 1 ? mailArt(m.art) : 'Mail'}
        </a>
      {/each}
      {#each k.links as l, i (i)}
        <!-- Nur http(s): Dienst und mehrfach.ts lassen nichts anderes durch. -->
        <a href={l.url} target="_blank" rel="noopener noreferrer" class={knopf}>
          <Icon name="arrow-right" size={15} /> {l.bezeichnung || l.url.replace(/^https?:\/\//, '').split('/')[0]}
        </a>
      {/each}
    </div>
    {#if !k.gesperrt && k.adressen.length > 1}
      <ul class="space-y-0.5 text-sm">
        {#each k.adressen as a, i (i)}<li><span class="text-muted">{adrArt(a.art)}:</span> {a.wert}</li>{/each}
      </ul>
    {/if}
    {#if !k.gesperrt && (k.beziehungen.length || zurueck.length)}
      <ul class="flex flex-wrap gap-2 text-sm" aria-label="Beziehungen">
        {#each k.beziehungen as b, i (i)}
          <li class="rounded-full border border-border px-2.5 py-0.5">
            <span class="text-muted">{b.art}:</span>
            {#if b.kontakt_id && namen.has(b.kontakt_id)}
              <a href="/k/{b.kontakt_id}" class="hover:underline">{namen.get(b.kontakt_id)}</a>
            {:else}{b.name || 'unbekannt'}{/if}
          </li>
        {/each}
        {#each zurueck as z (z.von + z.art)}
          <li class="rounded-full border border-border px-2.5 py-0.5">
            <span class="text-muted">ist {z.art} von</span> <a href="/k/{z.von}" class="hover:underline">{z.name}</a>
          </li>
        {/each}
      </ul>
    {/if}
  </header>

  {#if fehlermeldung}
    <p class="rounded-lg border border-fehler/40 bg-fehler/10 px-3 py-2 text-sm">{fehlermeldung}</p>
  {/if}
  {#if gespeichert || (form && 'gespeichert' in form)}
    <p class="rounded-lg border border-erfolg/40 bg-erfolg/10 px-3 py-2 text-sm">Gespeichert.</p>
  {/if}

  {#if k.gesperrt}
    <p class="rounded-lg border border-border px-3 py-3 text-sm text-muted">
      Dieser Kontakt ist verschlüsselt. Oben entsperren, dann erscheinen Name, Nummern und Adresse.
    </p>
  {:else}
    {#key k.geaendert_am + String(k.gesperrt)}
      <KontaktFormular
        kontakt={k}
        gruppen={data.gruppen}
        aktion="?/speichern"
        knopf="Speichern"
        abfangen={data.kontakt.privat ? speichern : null}
        {andere}
      />
    {/key}
  {/if}

  <section class="space-y-3" aria-labelledby="termine">
    <h2 id="termine" class="flex items-center gap-2 font-medium"><Icon name="calendar" size={16} /> Termine</h2>
    {#if k.termine.length === 0}
      <LeerZustand kompakt text="Noch kein Termin verknüpft." />
    {:else}
      <ul class="divide-y divide-border rounded-lg border border-border">
        {#each k.termine as t (t.ref)}
          <li class="flex min-h-11 items-center gap-3 px-3 py-2">
            <a
              href="{kalenderBasis}/?view=week{wocheVon(t.start) ? `&week=${wocheVon(t.start)}` : ''}"
              class="min-w-0 flex-1 hover:underline"
            >
              <span class="block truncate">{t.label || '(ohne Titel)'}</span>
              <span class="block text-xs text-muted">{zeitKurz(t.start)}</span>
            </a>
            <form method="POST" action="?/terminLoesen" use:enhance>
              <input type="hidden" name="ref" value={t.ref} />
              <button type="submit" class="grid size-9 place-items-center rounded-md text-muted hover:bg-surface-2 hover:text-text" aria-label="Verknüpfung lösen"><Icon name="x" size={14} /></button>
            </form>
          </li>
        {/each}
      </ul>
    {/if}

    <form method="GET" class="flex gap-2">
      <input
        name="terminsuche"
        value={data.terminsuche ?? ''}
        placeholder="Termin suchen…"
        aria-label="Termin suchen"
        class="min-h-11 min-w-0 flex-1 rounded-md border border-border-stark bg-surface-2 px-3 text-sm outline-none focus:border-accent-500 sm:min-h-9"
      />
      <Button type="submit" variant="ghost" size="sm"><Icon name="search" size={15} /> Suchen</Button>
    </form>
    {#if data.funde}
      {#if data.funde.stumm}
        <FehlerZustand kompakt ursache="Der Kalender antwortet gerade nicht." href="?terminsuche={encodeURIComponent(data.terminsuche ?? '')}" />
      {:else if data.funde.treffer.length === 0}
        <LeerZustand kompakt text="Kein Termin gefunden (60 Tage zurück bis 180 Tage voraus)." />
      {:else}
        <ul class="space-y-1">
          {#each data.funde.treffer as f (f.ref)}
            <li>
              <form method="POST" action="?/terminVerknuepfen" use:enhance class="flex items-center gap-3 rounded-md px-2 py-1 hover:bg-surface-2">
                <input type="hidden" name="ref" value={f.ref} />
                <input type="hidden" name="label" value={f.label} />
                <input type="hidden" name="start" value={f.start ?? ''} />
                <span class="min-w-0 flex-1 truncate text-sm">{f.label} <span class="text-muted">· {zeitKurz(f.start)}</span></span>
                <Button type="submit" variant="ghost" size="sm">Verknüpfen</Button>
              </form>
            </li>
          {/each}
        </ul>
      {/if}
    {/if}
  </section>

  <section class="space-y-3" aria-labelledby="projekte">
    <h2 id="projekte" class="flex items-center gap-2 font-medium"><Icon name="folder" size={16} /> Projekte</h2>
    {#if data.projekte.stumm}
      <p class="text-sm text-warnung">Die App Projekte antwortet gerade nicht.</p>
    {:else if data.projekte.liste.length === 0}
      <p class="text-sm text-muted">An keinem Projekt. Beteiligte trägst du in der App Projekte am Projekt ein.</p>
    {:else}
      <ul class="divide-y divide-border rounded-lg border border-border">
        {#each data.projekte.liste as p (p.id)}
          <li>
            <a
              href={projektUrl(p.slug, page.url.host)}
              class="flex min-h-11 items-center gap-3 px-3 py-2 hover:bg-surface-2"
            >
              <span class="min-w-0 flex-1">
                <span class="block truncate">{p.name}</span>
                {#if p.rolle || STATUS_TEXT[p.status]}
                  <span class="block truncate text-xs text-muted"
                    >{[p.rolle, STATUS_TEXT[p.status]].filter(Boolean).join(' · ')}</span
                  >
                {/if}
              </span>
              <span class="shrink-0 text-muted"><Icon name="arrow-right" size={14} /></span>
            </a>
          </li>
        {/each}
      </ul>
    {/if}
  </section>

  <section aria-label="Notizen">
    <NotizenBlock
      typ="kontakt"
      ref={k.id}
      label={notizLabel}
      notizen={data.notizen}
      {notizenBasis}
      fehler={notizFehler}
      {enhance}
    />
  </section>

  <form method="POST" action="?/loeschen" use:enhance class="border-t border-border pt-4">
    <button type="submit" class="inline-flex items-center gap-1.5 text-sm text-muted hover:text-fehler">
      <Icon name="archive" size={15} /> In den Papierkorb
    </button>
  </form>
</div>
