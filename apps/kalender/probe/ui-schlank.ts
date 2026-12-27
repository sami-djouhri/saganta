/**
 * Schlanker Ersatz für den Sammel-Export von `@saganta/ui` in der Ansichtsprobe.
 *
 * Der Sammel-Export zieht `UpdateBanner` mit, und der greift auf `$app/stores`
 * zu. Diesen Alias gibt es nur unter SvelteKit; in der Probe scheitert der
 * Import mit 500, und zwar bevor irgendetwas gerendert wird. Sichtbar ist dann
 * eine leere Seite, die wie ein Fehler in der geprüften Komponente aussieht.
 *
 * Das Icon selbst ist **nicht** nachgebaut, sondern dieselbe Datei wie in der
 * App. Ein Platzhalter-Icon würde genau das verstecken, wofür die Probe da ist:
 * Symbole, die fehlen oder die Zeilenhöhe verschieben.
 */
export { default as Icon } from '../../../packages/ui/src/components/Icon.svelte';
export { default as NotizenBlock } from '../../../packages/ui/src/components/NotizenBlock.svelte';
export { eingerueckt, projektBaum, type BaumZeile } from '../../../packages/ui/src/projektbaum';
export { projektUrl } from '../../../packages/ui/src/links';
export { default as LeerZustand } from '../../../packages/ui/src/components/LeerZustand.svelte';
export { default as FehlerZustand } from '../../../packages/ui/src/components/FehlerZustand.svelte';
export { ursacheAusStatus, ursacheVon } from '../../../packages/ui/src/zustand';
export { inhaltsfarbe } from '../../../packages/ui/src/kategorie';
