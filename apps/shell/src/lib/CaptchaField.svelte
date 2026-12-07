<script lang="ts">
  import { onMount, untrack } from 'svelte';

  // enabled = ob CAPTCHA_HMAC_KEY serverseitig gesetzt ist (aus load-Data). Ist es aus,
  // rendern wir nichts: captchaOk() lässt dann ohnehin alles durch.
  // stufe = vom Server verlangte Schwierigkeit (steigt nach Fehlversuchen,
  // lib/server/login-fehlversuche.ts). Ändert sie sich, wird der schon geholte
  // Token verworfen und mit der neuen Adresse frisch gelöst; sonst ginge der
  // nächste Versuch mit einer zu leichten Lösung raus.
  let { enabled = true, stufe = 0 }: { enabled?: boolean; stufe?: number } = $props();

  let element = $state<HTMLElement | null>(null);
  let letzteStufe = untrack(() => stufe);
  $effect(() => {
    const s = stufe;
    if (s === letzteStufe) return;
    letzteStufe = s;
    (element as (HTMLElement & { reset?: () => void }) | null)?.reset?.();
  });

  let ready = $state(false);
  onMount(() => {
    if (!enabled) return;
    // Widget-Script einmal laden (idempotent: define() ist gegen Doppelregistrierung geschützt).
    const src = '/captcha-guard/captcha-guard.js';
    if (!document.querySelector(`script[src="${src}"]`)) {
      const s = document.createElement('script');
      s.src = src;
      s.defer = true;
      s.onload = () => (ready = true);
      document.head.appendChild(s);
    } else {
      ready = true;
    }
  });
</script>

{#if enabled}
  <div class="cg-field">
    <!-- Web-Component: holt Challenge same-origin, löst PoW, legt Token in Hidden-Input "altcha". -->
    <captcha-guard
      bind:this={element}
      challenge-url={stufe > 0 ? `/captcha/challenge?stufe=${stufe}` : '/captcha/challenge'}
      field-name="altcha"
    ></captcha-guard>
    {#if !ready}<span class="cg-hint">Sicherheitsprüfung wird geladen …</span>{/if}
  </div>
{/if}

<style>
  .cg-field :global(.cg-box) {
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.8rem;
    color: var(--color-muted, #9aa4b2);
  }
  .cg-field :global(.cg-spinner) {
    width: 0.85rem;
    height: 0.85rem;
    border: 2px solid currentColor;
    border-top-color: transparent;
    border-radius: 50%;
    animation: cg-spin 0.8s linear infinite;
    opacity: 0.6;
  }
  .cg-field :global(captcha-guard[data-state='solved'] .cg-spinner) {
    display: none;
  }
  .cg-field :global(captcha-guard[data-state='error'] .cg-status) {
    /* Hier stand `var(--color-warm-400, #f59e0b)`, und `--color-warm-400`
       gibt es in der Palette nicht (nur 500 und 700). Gewirkt hat also immer
       der Rueckfall: Tailwinds Bernstein, fest verdrahtet, ohne Theme. Im
       hellen Theme sind das 2,1:1 -- ausgerechnet an der einen Stelle, an der
       jemand erfaehrt, warum seine Anmeldung nicht weitergeht. Ein
       `var(--x, rueckfall)` mit falschem Namen bricht nicht, es nimmt still
       den Rueckfall; die Token-Probe sieht solche Verweise nicht, sie zaehlt
       Tailwind-Klassen im Markup. Jetzt die Fehlerfarbe der Suite, geprueft
       6,5:1 hell und 7,8:1 dunkel. */
    color: var(--color-fehler);
  }
  .cg-hint {
    font-size: 0.75rem;
    color: var(--color-muted, #9aa4b2);
  }
  @keyframes cg-spin {
    to {
      transform: rotate(360deg);
    }
  }
</style>
