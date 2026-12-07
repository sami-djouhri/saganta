import { mount } from 'svelte';
import './probe.css';
import Probe from './Probe.svelte';

// Erfundene Titel fuer die [[-Vorschlaege; kein Netz, kein Dienst.
const TITEL = ['Gartenplan 2027', 'Garten: Hochbeet', 'Gartenschlauch kaufen', 'Ärger mit dem Gartentor'];
window.fetch = (async (eingabe: RequestInfo | URL) => {
  const url = new URL(String(eingabe), location.href);
  // Sichtmodell: ein eingerichteter, gesperrter Tresor (Pakete sind Attrappen,
  // geöffnet wird in seiten.ts durch Einsetzen von Klartext), kein Bestand.
  if (url.pathname === '/tresor') {
    return new Response(JSON.stringify({ tagebuch_status: 'ok', tagebuch: { kdf: 'PBKDF2-SHA256' }, notizen: { nk_wrap: 'x' } }));
  }
  if (url.pathname === '/bestand') return new Response('[]');
  const q = (url.searchParams.get('q') ?? '').toLocaleLowerCase('de-DE');
  const daten = TITEL.filter((t) => t.toLocaleLowerCase('de-DE').includes(q)).map((titel, i) => ({ id: i + 1, titel, archiviert: i === 2 }));
  return new Response(JSON.stringify(daten), { headers: { 'content-type': 'application/json' } });
}) as typeof fetch;

const seite = new URLSearchParams(location.search).get('seite');
if (seite) {
  const ziel = document.getElementById('app')!;
  ziel.className = 'mx-auto max-w-5xl p-4';
  import('./seiten').then((m) => m.seiteMounten(seite, ziel));
} else {
  mount(Probe, { target: document.getElementById('app')! });
}
