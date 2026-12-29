<script lang="ts">
  import { enhance } from '$app/forms';
  import { FehlerZustand, Icon, LeerZustand } from '@saganta/ui';
  import { TAGESTYPEN, gewichteListe } from '#lib/einstellungen.ts';
  import type { ActionData, PageData } from './$types';

  interface Props {
    data: PageData;
    form: ActionData;
  }
  let { data, form }: Props = $props();

  const gewichte = $derived(
    data.profil ? gewichteListe(data.profil.gewichte, data.profil.themen_namen) : [],
  );
  const feld =
    'rounded border border-border-stark bg-surface px-2 py-1 font-mono text-sm focus:border-accent-500 focus:outline-none';
</script>

<svelte:head>
  <title>Einstellungen · Saganta Nachrichten</title>
</svelte:head>

<section class="space-y-6">
  <header class="space-y-2">
    <p class="font-mono text-sm uppercase tracking-widest text-muted">Saganta · Nachrichten</p>
    <h1 class="font-display text-4xl leading-tight">Einstellungen</h1>
    <p class="text-muted">Welche Themen du siehst und hörst, und wann das Briefing am Lautsprecher kommt.</p>
  </header>

  {#if form && 'fehler' in form && form.fehler}
    <div class="rounded border border-warm-500/40 bg-warm-500/10 p-3 text-sm">{form.fehler}</div>
  {:else if form && 'gespeichert' in form}
    <div class="rounded border border-accent-500/40 p-3 text-sm text-akzent">Gespeichert.</div>
  {:else if form && 'zurueckgesetzt' in form}
    <div class="rounded border border-accent-500/40 p-3 text-sm text-akzent">Gelerntes zurückgesetzt.</div>
  {/if}

  {#if data.fehler}
    <FehlerZustand ursache="Der Nachrichtendienst ist gerade nicht erreichbar." />
  {:else if data.profil}
    {const p = $derived(data.profil)}
    <form method="POST" action="?/speichern" use:enhance={() => async ({ update }) => update({ reset: false })} class="space-y-6">
      <div class="rounded-lg border border-border bg-surface-2 p-5">
        <h2 class="font-display text-xl">Themen</h2>
        <p class="mt-1 text-sm text-muted">
          „In der App“ bestimmt die Reiter und was unter „Alle Themen“ steht, „Am Lautsprecher“ was
          das Haushaltsbriefing vorliest.
        </p>
        <table class="mt-4 w-full text-sm">
          <thead>
            <tr class="text-left font-mono text-xs uppercase tracking-wider text-muted">
              <th class="py-1 font-normal">Thema</th>
              <th class="w-28 py-1 text-center font-normal">In der App</th>
              <th class="w-32 py-1 text-center font-normal">Am Lautsprecher</th>
            </tr>
          </thead>
          <tbody>
            {#each Object.entries(p.themen_namen) as [id, name] (id)}
              <tr class="border-t border-border">
                <td class="py-2">{name}</td>
                <td class="py-0.5 text-center">
                  <!-- Das Label ist die Tippflaeche (44 px), das Kaestchen bleibt klein. -->
                  <label class="inline-grid size-11 cursor-pointer place-items-center">
                    <input
                      type="checkbox"
                      name="app:{id}"
                      checked={p.themen[id]?.app}
                      aria-label="{name} in der App"
                      class="size-4 accent-accent-500"
                    />
                  </label>
                </td>
                <td class="py-0.5 text-center">
                  <!-- Das Label ist die Tippflaeche (44 px), das Kaestchen bleibt klein. -->
                  <label class="inline-grid size-11 cursor-pointer place-items-center">
                    <input
                      type="checkbox"
                      name="briefing:{id}"
                      checked={p.themen[id]?.briefing}
                      aria-label="{name} am Lautsprecher"
                      class="size-4 accent-accent-500"
                    />
                  </label>
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>

      <div class="space-y-4 rounded-lg border border-border bg-surface-2 p-5">
        <h2 class="font-display text-xl">Briefing am Lautsprecher</h2>
        <label class="flex items-center gap-2 text-sm">
          <input type="checkbox" name="im_haushalt" checked={p.im_haushalt} class="size-4 accent-accent-500" />
          Ich gehöre zum Haushalt (meine Zeiten und Themen zählen mit)
        </label>
        <label class="flex items-center gap-2 text-sm">
          Länge
          <input
            type="number"
            name="briefing_minuten"
            min="1"
            max="15"
            value={p.briefing_minuten}
            class="{feld} w-16"
          />
          Minuten
        </label>
        <div>
          <p class="text-sm">Uhrzeit je Tagestyp</p>
          <p class="text-xs text-muted">
            Leer lassen heißt: an dem Tag richtet sich das Briefing nach der Aufstehzeit aus dem
            Kalender. Im Haushalt gewinnt die früheste Zeit.
          </p>
          <div class="mt-2 grid gap-2 sm:grid-cols-2">
            {#each TAGESTYPEN as t (t.id)}
              <label class="flex items-center justify-between gap-3 text-sm">
                <span>{t.name}</span>
                <input type="time" name="zeit:{t.id}" value={p.briefing_zeiten[t.id] ?? ''} class={feld} />
              </label>
            {/each}
          </div>
        </div>
      </div>

      <button
        type="submit"
        class="inline-flex items-center gap-2 rounded-md bg-accent-500 px-4 py-2 text-sm font-medium text-accent-ink hover:bg-accent-400"
      >
        <Icon name="check" size={16} /> Speichern
      </button>
    </form>

    <div class="rounded-lg border border-border bg-surface-2 p-5">
      <h2 class="font-display text-xl">Was die App gelernt hat</h2>
      <p class="mt-1 text-sm text-muted">
        Aus „Mehr davon“, „Weniger davon“ und Gelesenem, ohne Sprachmodell. Plus hebt eine Meldung,
        Minus senkt sie.
      </p>
      {#if gewichte.length}
        <ul class="mt-3 space-y-1 text-sm">
          {#each gewichte as g (g.art + g.name)}
            <li class="flex items-baseline justify-between gap-3">
              <span>
                <span class="font-mono text-xs uppercase tracking-wider text-muted">{g.art === 'thema' ? 'Thema' : 'Quelle'}</span>
                <span class="ml-2">{g.name}</span>
              </span>
              <span class="font-mono {g.wert > 0 ? 'text-akzent' : 'text-kupfer'}">
                {g.wert > 0 ? '+' : ''}{g.wert.toFixed(2)}
              </span>
            </li>
          {/each}
        </ul>
        <form method="POST" action="?/zuruecksetzen" use:enhance class="mt-4">
          <button type="submit" class="text-xs text-muted underline hover:text-text">Gelerntes zurücksetzen</button>
        </form>
      {:else}
        <LeerZustand text="Noch nichts gelernt." kompakt class="mt-3" />
      {/if}
    </div>

    {#if data.admin}
      <a href="/quellen" class="inline-flex items-center gap-2 text-sm text-muted hover:text-akzent-stark">
        <Icon name="globe" size={15} /> Quellen verwalten
      </a>
    {/if}
  {/if}
</section>
