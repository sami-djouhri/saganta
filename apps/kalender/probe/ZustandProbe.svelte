<script lang="ts">
  import { FehlerZustand, LeerZustand, ursacheAusStatus } from '@saganta/ui';
  import { KATEGORIE_NAMEN, kategorieFarbe, kategorieStil } from '@saganta/ui/kategorie';
  import { DAYTYPE_DOT, DAYTYPE_LABEL, DAYTYPE_TINT } from '../src/lib/cal';
</script>

<main class="mx-auto max-w-2xl space-y-8 p-6">
  <section class="space-y-2">
    <h2 class="text-xs uppercase tracking-wide text-muted">Kategorien als Pille, Punkt und Flaeche</h2>
    <div class="flex flex-wrap gap-2">
      {#each KATEGORIE_NAMEN as name, i (name)}
        <span class="rounded-full border px-2.5 py-0.5 text-xs" style={kategorieStil(i + 1)}>{name}</span>
      {/each}
    </div>
    <div class="flex flex-wrap gap-4 text-sm">
      {#each KATEGORIE_NAMEN as name, i (name)}
        <span class="inline-flex items-center gap-1.5"><span class="size-2.5 rounded-full" style="background-color:{kategorieFarbe(i + 1)}"></span>{name}</span>
      {/each}
    </div>
    <div class="grid grid-cols-4 gap-2">
      {#each Object.keys(DAYTYPE_DOT) as t (t)}
        <div class="rounded-md border border-border p-3 text-sm" style="background-color:{DAYTYPE_TINT[t]}">
          <span class="inline-flex items-center gap-1.5"><span class="size-2 rounded-full" style="background-color:{DAYTYPE_DOT[t]}"></span>{DAYTYPE_LABEL[t] ?? t}</span>
        </div>
      {/each}
    </div>
  </section>
  <section class="space-y-2">
    <h2 class="text-xs uppercase tracking-wide text-muted">Hauptliste leer, mit Knopf</h2>
    <div class="rounded-lg border border-border">
      <LeerZustand icon="trash" text="Der Papierkorb ist leer." knopf={{ label: 'Zum Kalender', href: '#' }} />
    </div>
  </section>
  <section class="space-y-2">
    <h2 class="text-xs uppercase tracking-wide text-muted">Hauptliste leer, Formular als Knopf</h2>
    <LeerZustand icon="users" text="Noch keine Kontakte, aber die aus dem Kalender lassen sich übernehmen.">
      <button class="h-10 rounded-md bg-accent-500 px-4 text-sm font-semibold text-accent-ink">Aus dem Kalender übernehmen</button>
    </LeerZustand>
  </section>
  <section class="space-y-2">
    <h2 class="text-xs uppercase tracking-wide text-muted">Abschnitt leer (kompakt)</h2>
    <LeerZustand kompakt text="Keine Meilensteine." />
    <LeerZustand kompakt text="Kein Mailkonto verbunden." knopf={{ label: 'Jetzt eines verbinden', href: '#' }} />
  </section>
  <section class="space-y-2">
    <h2 class="text-xs uppercase tracking-wide text-muted">Ladefehler</h2>
    <FehlerZustand ursache={ursacheAusStatus(502, 'Der Kalender-Dienst')} />
    <FehlerZustand ursache="Gerade nicht erreichbar: das Briefing und die Aufgaben, die Anzeige ist deshalb eingeschränkt." />
  </section>
  <section class="space-y-2">
    <h2 class="text-xs uppercase tracking-wide text-muted">Abschnitt-Fehler (kompakt)</h2>
    <FehlerZustand kompakt ursache="Die Verweise ließen sich gerade nicht laden." />
  </section>
</main>
