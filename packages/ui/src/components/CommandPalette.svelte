<script lang="ts">
  import { onMount, tick } from 'svelte';
  import Icon from './Icon.svelte';

  interface Command {
    id: string;
    label: string;
    hint?: string;
    run: () => void;
  }

  interface Props {
    commands: Command[];
  }
  let { commands }: Props = $props();

  let input: HTMLInputElement;
  async function anzeigen() {
    query = '';
    selected = 0;
    open = true;
    await tick();
    dialog?.showModal();
    input.focus();
    if (listEl) listEl.scrollTop = 0;
  }

  let open = $state(false);
  let query = $state('');
  let dialog: HTMLDialogElement | undefined = $state();
  let listEl: HTMLUListElement | undefined = $state();
  // Hervorgehobener Eintrag für Pfeiltasten-Navigation.
  let selected = $state(0);

  const begriffe = $derived(query.trim().toLowerCase().split(/\s+/));
  const filtered = $derived(
    query.trim()
      ? commands.filter((c) => begriffe.every((wort) => c.label.toLowerCase().includes(wort)))
      : commands,
  );

  // Neue Eingabe → Auswahl auf den ersten Treffer; sonst nur an die Länge klemmen
  // (verhindert Out-of-Bounds und falschen aria-activedescendant nach dem Filtern).
  let lastQuery = '';
  $effect(() => {
    if (query !== lastQuery) {
      lastQuery = query;
      if (listEl) listEl.scrollTop = 0;
      selected = 0;
    } else if (selected > filtered.length - 1) {
      selected = Math.max(0, filtered.length - 1);
    }
  });

  // Ausgewählten Eintrag im Blick halten, wenn er unter-/oberhalb des Sichtfelds liegt.
  $effect(() => {
    if (!open) return;
    const el = listEl?.querySelector<HTMLElement>(`[data-idx="${selected}"]`);
    el?.scrollIntoView({ block: 'nearest' });
  });

  function runAt(i: number) {
    const cmd = filtered[i];
    if (cmd) {
      cmd.run();
      dialog?.close();
    }
  }

  // Navigation im Suchfeld: Pfeile wählen, Enter führt aus.
  function onInputKey(e: KeyboardEvent) {
    if (e.isComposing) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      selected = filtered.length ? (selected + 1) % filtered.length : 0;
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      selected = filtered.length ? (selected - 1 + filtered.length) % filtered.length : 0;
    } else if (e.key === 'Enter') {
      e.preventDefault();
      runAt(selected);
    }
  }

  function handleKey(e: KeyboardEvent) {
    if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
      e.preventDefault();
      anzeigen();
    }
  }

  onMount(() => {
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  });
</script>

<button
  type="button"
  onclick={anzeigen}
  aria-label="Apps und Aktionen suchen"
  aria-haspopup="dialog"
  aria-keyshortcuts="Control+k Meta+k"
  title="Apps und Aktionen suchen (Strg K oder ⌘ K)"
  class="inline-flex min-h-11 min-w-11 items-center justify-center gap-2 rounded-md text-muted hover:bg-surface-2 hover:text-text sm:border sm:border-border-stark sm:px-3"
>
  <Icon name="search" size={18} />
  <span class="hidden text-sm sm:inline">Suchen</span>
</button>

<dialog
  aria-label="Apps und Aktionen"
  bind:this={dialog}
  class="mx-auto mt-[min(12dvh,8rem)] max-h-[84dvh] w-[calc(100%-2rem)] max-w-xl overflow-hidden rounded-xl open:flex open:flex-col border border-border bg-surface-2 p-0 text-text shadow-2xl backdrop:bg-black/40"
  onclose={() => (open = false)}
>
  <div class="flex shrink-0 items-center gap-2 border-b border-border py-1 pl-4 pr-1 focus-within:border-akzent">
    <Icon name="search" size={18} />
    <input
      type="text"
      bind:value={query}
      onkeydown={onInputKey}
      placeholder="Apps und Aktionen…"
      role="combobox"
      aria-expanded="true"
      aria-controls="cmd-list"
      aria-activedescendant={filtered[selected]?.id ? `cmd-${filtered[selected]?.id}` : undefined}
      aria-label="Aktion suchen"
      class="min-h-11 min-w-0 flex-1 bg-transparent outline-none placeholder:text-muted"
      bind:this={input}
    />
    <button
      type="button"
      aria-label="Suche schließen"
      onclick={() => dialog?.close()}
      class="grid size-11 shrink-0 place-items-center rounded-lg text-muted hover:bg-surface hover:text-text"
    >
      <Icon name="x" size={20} />
    </button>
  </div>
  {#if !filtered.length}
    <div class="flex flex-col items-center gap-2 p-4">
      <p role="status" class="text-sm text-muted">Keine Treffer</p>
      <button
        type="button"
        class="min-h-11 rounded-lg bg-surface px-4 font-medium text-akzent"
        onclick={() => { query = ''; input.focus(); }}
      >Alle Aktionen anzeigen</button>
    </div>
  {/if}
  <ul id="cmd-list" role="listbox" bind:this={listEl} class="min-h-0 max-h-96 overflow-y-auto overscroll-contain p-2 empty:hidden">
    {#each filtered as cmd, i (cmd.id)}
      <li role="none">
        <button
          type="button"
          id="cmd-{cmd.id}"
          role="option"
          aria-selected={i === selected}
          data-idx={i}
          tabindex="-1"
          class="flex min-h-11 w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-left"
          class:bg-accent-500={i === selected}
          class:text-accent-ink={i === selected}
          onmousemove={() => (selected = i)}
          onclick={() => runAt(i)}
        >
          <span>{cmd.label}</span>
          {#if cmd.hint}<kbd class="text-xs" class:text-muted={i !== selected} class:text-accent-ink={i === selected}>{cmd.hint}</kbd>{/if}
        </button>
      </li>
    {/each}
  </ul>
</dialog>
