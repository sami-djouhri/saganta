<script lang="ts">
  import { enhance } from '$app/forms';
  import { Icon } from '@saganta/ui';
  import type { Aufgabe, Liste, Projekt } from '#lib/aufgaben-bff.ts';
  import type { NotizKurz } from '#lib/server/notizen.ts';
  import { woEtikett } from '#lib/wo.ts';
  import { PRIO_STIL, alterEtikett, datumsEtikett, dauer, istOffen, istUeberfaellig, turnusEtikett, unterFortschritt } from '#lib/ordnen.ts';
  import { fristEtikett, istHoch } from '#lib/ueberblick.ts';
  import { fokus } from '#lib/fokus-speicher.svelte.ts';

  interface Props {
    aufgabe: Aufgabe;
    heute: string;
    projekt?: Projekt | null;
    liste?: Liste | null;
    notizen?: NotizKurz[];
    /** Zeigt Frist und Plantag. Im Archiv ueberfluessig. */
    zeigeDatum?: boolean;
    /** Zeigt Bereich oder Projekt; aus, wenn die Seite schon danach filtert. */
    zeigeBereich?: boolean;
    wartet?: string | null;
    /** Zeigt immer, seit wann es die Aufgabe gibt (Seite Alle); sonst erst ab 30 Tagen als Hinweis. */
    zeigeAlter?: boolean;
    oeffnen?: (a: Aufgabe) => void;
  }
  let {
    aufgabe,
    heute,
    projekt = null,
    liste = null,
    notizen = [],
    zeigeDatum = true,
    zeigeBereich = true,
    wartet = null,
    zeigeAlter = false,
    oeffnen,
  }: Props = $props();

  const offen = $derived(istOffen(aufgabe));
  const ueber = $derived(offen && istUeberfaellig(aufgabe, heute));
  const kante = $derived(
    !offen
      ? 'bg-erfolg'
      : ueber
        ? 'bg-fehler'
        : istHoch(aufgabe)
          ? 'bg-accent-500'
          : aufgabe.priority === 'niedrig'
            ? 'bg-transparent'
            : 'bg-accent-500/35',
  );
  const unter = $derived(unterFortschritt(aufgabe));
  const zeit = $derived(
    aufgabe.scheduled_start && aufgabe.scheduled_start.slice(0, 10) === heute
      ? aufgabe.scheduled_start.slice(11, 16)
      : aufgabe.due_date === heute && aufgabe.due_time
        ? aufgabe.due_time
        : '',
  );

  interface Teil {
    text: string;
    klasse?: string;
    titel?: string;
  }
  const teile = $derived.by(() => {
    const t: Teil[] = [];
    // Das Projekt vorn und immer, damit es in einer langen Zeile nicht abgeschnitten wird (wie die App seit 0.13.0).
    if (projekt) t.push({ text: `▸ ${projekt.name}`, klasse: 'font-semibold text-akzent', titel: 'Projekt' });
    if (!offen) t.push({ text: 'erledigt', klasse: 'font-medium text-erfolg' });
    if (offen && wartet) t.push({ text: wartet, klasse: 'font-medium', titel: 'Wiedervorlage im Dialog unter „Warten“' });
    if (zeit) t.push({ text: zeit, klasse: 'font-medium text-akzent' });
    const frist = offen && zeigeDatum ? fristEtikett(aufgabe, heute) : null;
    if (frist)
      t.push({ text: frist.text, klasse: frist.d === 'ueber' ? 'font-medium text-fehler' : frist.d === 'bald' ? 'font-medium text-akzent' : '' });
    if (offen && zeigeDatum && aufgabe.planned_date && aufgabe.planned_date > heute)
      t.push({ text: `geplant ${datumsEtikett(aufgabe.planned_date, heute)}` });
    if (offen && !aufgabe.due_date && aufgabe.planned_date === heute) t.push({ text: 'vorgemerkt' });
    if (zeigeBereich && liste && !projekt) t.push({ text: liste.name, titel: 'Bereich' });
    if (aufgabe.weitere_projekte?.length) t.push({ text: `+${aufgabe.weitere_projekte.length} Projekte` });
    if (offen && aufgabe.estimated_minutes) t.push({ text: dauer(aufgabe.estimated_minutes) });
    if (aufgabe.turnus_tage)
      t.push({ text: `↻ ${turnusEtikett(aufgabe.turnus_tage)}`, titel: `wiederholt sich ${aufgabe.turnus_tage} Tage nach dem Abhaken` });
    const wo = woEtikett(aufgabe.wo, aufgabe.ort_name);
    if (offen && wo) t.push({ text: wo, titel: 'wo zu erledigen; kommt nicht in den Tagesplan, wenn unterwegs oder an einem Ort' });
    if (offen && unter) t.push({ text: `${unter.erledigt}/${unter.gesamt} Schritte` });
    if (notizen.length) t.push({ text: notizen.length === 1 ? '1 Notiz' : `${notizen.length} Notizen` });
    // Bleibt liegen. Nicht als Vorwurf, sondern damit „machen oder streichen" sichtbar wird.
    if (offen && (aufgabe.defer_count ?? 0) >= 3) t.push({ text: `${aufgabe.defer_count}× verschoben`, klasse: 'text-warnung' });
    // Wartendes liegt mit Absicht; der Hinweis riete sonst zu dem, was schon geschehen ist.
    const alter = offen ? alterEtikett(aufgabe.angelegt_am, heute, !wartet) : null;
    if (alter && (alter.warnung || zeigeAlter))
      t.push({ text: alter.text, klasse: alter.warnung ? 'text-warnung' : '', titel: alter.titel });
    if (fokus.aktiv?.aufgabeId === aufgabe.id) t.push({ text: 'im Fokus', klasse: 'font-medium text-akzent' });
    return t;
  });
</script>

<li
  class="group flex items-stretch overflow-hidden rounded-xl bg-surface-2/70 transition-colors duration-fast ease-saganta hover:bg-surface-2"
>
  <span class="w-[3px] shrink-0 {kante}" title="Priorität {PRIO_STIL[aufgabe.priority]?.label ?? aufgabe.priority}"></span>
  <!-- Abhaken: das eine, was hier immer sofort gehen muss. Eigenes Formular,
       damit es ohne JavaScript traegt. -->
  <form method="POST" action="?/umschalten" use:enhance class="flex items-center px-3">
    <input type="hidden" name="id" value={aufgabe.id} />
    <input type="hidden" name="erledigt" value={String(aufgabe.completed)} />
    <button
      type="submit"
      class="relative grid size-5 shrink-0 place-items-center rounded-md border-2 before:absolute before:-inset-3 before:content-[''] transition-colors duration-fast ease-saganta {aufgabe.completed
        ? 'border-erfolg bg-erfolg text-surface'
        : 'border-accent-500 text-transparent hover:text-akzent'}"
      aria-label={aufgabe.completed ? `${aufgabe.title} wieder öffnen` : `${aufgabe.title} abhaken`}
    >
      <Icon name="check" size={13} />
    </button>
  </form>

  <button
    type="button"
    onclick={() => oeffnen?.(aufgabe)}
    class="min-w-0 flex-1 py-2 pr-3 text-left"
    aria-label="{aufgabe.title} öffnen"
  >
    <span
      class="line-clamp-2 text-[0.95rem] font-semibold {aufgabe.completed ? 'text-muted line-through' : 'text-text'}"
      >{aufgabe.title}</span
    >
    {#if teile.length}
      <span class="mt-0.5 block truncate text-xs text-muted">
        {#each teile as teil, i (i)}{#if i > 0}<span aria-hidden="true">{' · '}</span>{/if}<span
            class={teil.klasse ?? ''}
            title={teil.titel}>{teil.text}</span
          >{/each}
      </span>
    {/if}
  </button>
</li>
