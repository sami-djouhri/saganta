<script lang="ts">
  import { tresor } from '#lib/sicht/tresor.svelte.ts';

  let {
    url,
    beschriftung,
    chiffriertMime = null,
  }: {
    url: string;
    beschriftung: string;
    /** Verschlüsselter Anhang einer privaten Notiz: im Browser öffnen, mit diesem Typ. */
    chiffriertMime?: string | null;
  } = $props();

  let quelle = $state('');
  let fehlgeschlagen = $state(false);

  $effect(() => {
    let aktiv = true;
    let objektAdresse = '';
    const holen = chiffriertMime
      ? tresor.dateiHolen(url, chiffriertMime).then((b) => {
          if (!b) throw new Error('gesperrt');
          return b;
        })
      : fetch(url).then((res) => {
          if (!res.ok) throw new Error(String(res.status));
          return res.blob();
        });
    holen
      .then((blob) => {
        if (!aktiv) return;
        objektAdresse = URL.createObjectURL(blob);
        quelle = objektAdresse;
      })
      .catch(() => {
        if (aktiv) fehlgeschlagen = true;
      });
    return () => {
      aktiv = false;
      if (objektAdresse) URL.revokeObjectURL(objektAdresse);
    };
  });
</script>

{#if quelle && !fehlgeschlagen}
  <figure class="min-w-0">
    <img
      src={quelle}
      alt={beschriftung}
      loading="lazy"
      class="max-h-56 w-auto max-w-full rounded-md border border-border object-contain"
    />
    <figcaption class="mt-1 truncate text-xs text-muted">{beschriftung}</figcaption>
  </figure>
{/if}
