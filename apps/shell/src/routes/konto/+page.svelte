<script lang="ts">
  import { enhance } from '$app/forms';
  import { page } from '$app/state';
  import { Button, FehlerZustand } from '@saganta/ui';
  import type { ActionData, PageData } from './$types';

  interface Props {
    data: PageData;
    form: ActionData;
  }
  let { data, form }: Props = $props();

  let pwGeaendert = $derived(page.url.searchParams.get('pwOk') === '1');
  let freischalten = $state(false);
  let aendern = $state(false);

  const datum = (iso: string) =>
    new Date(iso).toLocaleDateString('de-DE', {
      day: 'numeric',
      month: 'long',
      year: 'numeric',
      timeZone: 'Europe/Berlin',
    });
</script>

<section class="mx-auto max-w-2xl space-y-8">
  <header class="space-y-1">
    <h1 class="font-display text-3xl">Konto</h1>
    <p class="text-muted">
      Anmeldedaten. Gilt für alle Saganta-Apps, denn sie teilen sich eine Anmeldung.
    </p>
  </header>

  <!-- Wer bin ich: immer sichtbar, auch ohne Freigabe. Das ist keine
       schützenswerte Information, und ohne sie wirkt die Passwortabfrage wie
       eine zweite Anmeldung an einem fremden Ort. -->
  <div class="flex items-center gap-4 rounded-lg border border-border bg-surface-2 p-5">
    <div
      class="grid size-12 shrink-0 place-items-center rounded-full bg-accent-500/15 font-display text-xl text-akzent"
      aria-hidden="true"
    >
      {(data.konto.name ?? data.konto.email).charAt(0).toUpperCase()}
    </div>
    <div class="min-w-0 flex-1">
      {#if data.konto.name}
        <div class="truncate font-medium text-text">{data.konto.name}</div>
      {/if}
      <div class="truncate text-sm text-muted">{data.konto.email}</div>
    </div>
  </div>

  {#if pwGeaendert}
    <div class="rounded-md border border-erfolg/40 bg-erfolg/10 px-4 py-3 text-erfolg" role="status">
      <span class="font-medium">Passwort geändert.</span>
      Andere Geräte wurden abgemeldet und müssen sich neu anmelden.
    </div>
  {/if}

  {#if !data.freigegeben}
    <!-- ── Zweite Tür ────────────────────────────────────────────────────── -->
    <div class="space-y-5 rounded-lg border border-border bg-surface-2 p-6">
      <div class="space-y-1">
        <h2 class="font-display text-xl">Bitte Passwort bestätigen</h2>
        <p class="text-sm text-muted">
          Die Anmeldung in den Apps hält lange und gilt überall. Für Änderungen am Konto fragen
          wir deshalb noch einmal nach, auch wenn du angemeldet bist.
        </p>
      </div>

      {#if form?.fehler}
        <div class="rounded-md border border-fehler/40 bg-fehler/10 px-4 py-2 text-fehler" role="alert">
          {form.fehler}
        </div>
      {/if}

      <form
        method="POST"
        action="?/freischalten"
        class="space-y-4"
        use:enhance={() => {
          freischalten = true;
          return async ({ update }) => {
            await update();
            freischalten = false;
          };
        }}
      >
        <div class="space-y-2">
          <label for="passwort" class="block text-sm font-medium">Passwort</label>
          <input
            id="passwort"
            name="passwort"
            type="password"
            autocomplete="current-password"
            required
            class="w-full rounded-md border border-border-stark bg-surface px-3 py-2 text-text"
          />
        </div>
        <div class="flex items-center justify-between gap-3">
          <a
            href="/"
            class="text-sm text-muted transition-colors duration-fast ease-saganta hover:text-text"
            >← Zurück</a
          >
          <Button type="submit" variant="primary" loading={freischalten}>
            {freischalten ? 'Prüfe…' : 'Weiter'}
          </Button>
        </div>
      </form>

      <p class="border-t border-border pt-4 text-sm text-muted">
        Passwort vergessen? <a
          href="/forgot"
          class="text-akzent underline-offset-2 hover:underline">Neues Passwort anfordern</a
        >
      </p>
    </div>
  {:else}
    <!-- ── Konto offen ───────────────────────────────────────────────────── -->
    <div class="flex items-center justify-between gap-3 rounded-md border border-erfolg/30 bg-erfolg/5 px-4 py-2">
      <p class="text-sm text-muted">
        Konto für die nächsten Minuten entsperrt.
      </p>
      <form method="POST" action="?/sperren">
        <button
          type="submit"
          class="text-sm text-muted underline-offset-2 transition-colors duration-fast ease-saganta hover:text-text hover:underline"
        >
          Wieder sperren
        </button>
      </form>
    </div>

    <div class="space-y-5 rounded-lg border border-border bg-surface-2 p-6">
      <div class="space-y-1">
        <h2 class="font-display text-xl">Passwort ändern</h2>
        <p class="text-sm text-muted">
          Mindestens 8 Zeichen. Alle anderen Geräte werden dabei abgemeldet.
        </p>
      </div>

      {#if form?.pwFehler}
        <div class="rounded-md border border-fehler/40 bg-fehler/10 px-4 py-2 text-fehler" role="alert">
          {form.pwFehler}
        </div>
      {/if}

      <form
        method="POST"
        action="?/passwortAendern"
        class="space-y-4"
        use:enhance={() => {
          aendern = true;
          return async ({ update }) => {
            await update();
            aendern = false;
          };
        }}
      >
        <div class="space-y-2">
          <label for="aktuellesPasswort" class="block text-sm font-medium">Aktuelles Passwort</label>
          <input
            id="aktuellesPasswort"
            name="aktuellesPasswort"
            type="password"
            autocomplete="current-password"
            required
            class="w-full rounded-md border border-border-stark bg-surface px-3 py-2 text-text"
          />
        </div>
        <div class="space-y-2">
          <label for="neuesPasswort" class="block text-sm font-medium">Neues Passwort</label>
          <input
            id="neuesPasswort"
            name="neuesPasswort"
            type="password"
            autocomplete="new-password"
            minlength="8"
            required
            class="w-full rounded-md border border-border-stark bg-surface px-3 py-2 text-text"
          />
        </div>
        <div class="space-y-2">
          <label for="bestaetigung" class="block text-sm font-medium">Neues Passwort wiederholen</label>
          <input
            id="bestaetigung"
            name="bestaetigung"
            type="password"
            autocomplete="new-password"
            minlength="8"
            required
            class="w-full rounded-md border border-border-stark bg-surface px-3 py-2 text-text"
          />
        </div>
        <div class="flex justify-end pt-1">
          <Button type="submit" variant="primary" loading={aendern}>
            {aendern ? 'Ändere…' : 'Passwort ändern'}
          </Button>
        </div>
      </form>
    </div>

    <!-- ── Konto löschen ─────────────────────────────────────────────────
         Ein Antrag mit Bedenkzeit, kein Sofortknopf: das Konto liegt in zwölf
         Diensten, und gelöscht wird auf dem Wirt (docs/KONTO_LOESCHEN.md). -->
    <div class="space-y-4 rounded-lg border border-fehler/30 bg-surface-2 p-6">
      <h2 class="font-display text-xl">Konto löschen</h2>
      {#if form?.loeschFehler}
        <div class="rounded-md border border-fehler/40 bg-fehler/10 px-4 py-2 text-fehler" role="alert">
          {form.loeschFehler}
        </div>
      {/if}
      {#if !data.loeschantrag}
        <FehlerZustand ursache="Der Stand des Löschantrags ist gerade nicht abrufbar." kompakt />
      {:else if !data.loeschantrag.moeglich}
        <p class="text-sm text-muted">{data.loeschantrag.grund}</p>
      {:else if data.loeschantrag.faellig_am}
        <p class="text-sm text-text">
          Dieses Konto wird am <strong>{datum(data.loeschantrag.faellig_am)}</strong> gelöscht, mit allen
          Daten in allen Saganta-Apps. Bis dahin kannst du den Antrag zurücknehmen.
        </p>
        {#if data.loeschantrag.letzter_fehler}
          <p class="text-sm text-fehler">
            Der letzte Versuch ist nicht durchgelaufen: {data.loeschantrag.letzter_fehler}. Er wird
            wiederholt.
          </p>
        {/if}
        <form method="POST" action="?/loeschantragZuruecknehmen" use:enhance>
          <Button type="submit" variant="primary">Antrag zurücknehmen</Button>
        </form>
      {:else}
        <p class="text-sm text-muted">
          Löscht das Konto und alle Daten in allen Saganta-Apps: Termine, Aufgaben, Notizen,
          Tagebuch, Lager, Fitness, MealPrep und die Anmeldung. Gelöscht wird nach
          {data.loeschantrag.bedenkzeit_tage} Tagen; bis dahin lässt sich der Antrag zurücknehmen.
        </p>
        <form method="POST" action="?/loeschantragStellen" class="space-y-3" use:enhance>
          <label for="bestaetigung" class="block text-sm font-medium">
            Zur Bestätigung <span class="font-mono">KONTO LOESCHEN</span> eintippen
          </label>
          <input
            id="bestaetigung"
            name="bestaetigung"
            autocomplete="off"
            required
            class="w-full rounded-md border border-border-stark bg-surface px-3 py-2 text-text"
          />
          <div class="flex justify-end">
            <Button type="submit" variant="primary">Löschen beantragen</Button>
          </div>
        </form>
      {/if}
    </div>
  {/if}

  <p class="text-sm text-muted">
    Aussehen und Sprache stehen unter <a
      href="/settings"
      class="text-akzent underline-offset-2 hover:underline">Einstellungen</a
    >.
  </p>
</section>
