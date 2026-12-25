import { tick } from 'svelte';

export function zielIndex(key: string, index: number, anzahl: number, spalten: number) {
  if (!anzahl) return;
  switch (key) {
    case 'Home': return 0;
    case 'End': return anzahl - 1;
    case 'ArrowDown': return index < 0 ? 0 : Math.min(index + spalten, anzahl - 1);
    case 'ArrowUp': return index < 0 ? anzahl - 1 : Math.max(index - spalten, 0);
    case 'ArrowLeft': if (spalten > 1) return Math.max(index - 1, 0); break;
    case 'ArrowRight': if (spalten > 1) return Math.min(index + 1, anzahl - 1); break;
  }
}

/** Gemeinsame Tastatur- und Fokussteuerung für beide Menüs der Kopfzeile. */
export function menue(wrap: HTMLElement, { spalten, setzen }: {
  spalten: number;
  setzen: (offen: boolean) => void;
}) {
  const knopf = wrap.querySelector('button')!;
  const offen = () => knopf.getAttribute('aria-expanded') === 'true';

  function ausserhalb(event: Event) {
    if (offen() && !event.composedPath().includes(wrap)) setzen(false);
  }

  async function taste(event: KeyboardEvent) {
    if (event.altKey || event.ctrlKey || event.metaKey || event.defaultPrevented) return;
    if (event.key === 'Escape' && offen()) {
      event.preventDefault();
      setzen(false);
      knopf.focus();
      return;
    }
    if (!offen()) {
      if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
      event.preventDefault();
      setzen(true);
      await tick();
      if (!offen() || document.activeElement !== knopf) return;
    }
    const links = Array.from(wrap.querySelectorAll<HTMLElement>('[role="menuitem"]:not(:disabled)'));
    const index = zielIndex(event.key, links.indexOf(event.target as HTMLElement), links.length, spalten);
    if (index !== undefined) {
      event.preventDefault();
      links[index]?.focus();
    }
  }

  wrap.addEventListener('keydown', taste);
  document.addEventListener('focusin', ausserhalb);
  document.addEventListener('click', ausserhalb);
  return {
    destroy() {
      wrap.removeEventListener('keydown', taste);
      document.removeEventListener('focusin', ausserhalb);
      document.removeEventListener('click', ausserhalb);
    },
  };
}
