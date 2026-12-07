export const APP_NAME = 'Aufgaben';
export const APP_ID = 'aufgaben';

/** Die Navigation der App. `icon` sind Namen aus der Registry in `@saganta/ui`. */
export const NAV = [
  { href: '/', label: 'Heute', icon: 'sun' },
  { href: '/alle', label: 'Alle Aufgaben', kurz: 'Alle', icon: 'list-todo' },
  { href: '/projekte', label: 'Bereiche und Projekte', kurz: 'Bereiche', icon: 'folder' },
  { href: '/archiv', label: 'Erledigt', icon: 'circle-check' },
  { href: '/papierkorb', label: 'Papierkorb', icon: 'trash-2' },
] as const;
