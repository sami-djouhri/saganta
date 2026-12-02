// Heute und Alle offline mit erfundenen Daten. ?seite=heute|alle, ?fokus=1
// legt einen laufenden Fokus in den localStorage (in index.html, weil der
// Fokus-Speicher ihn schon beim Import liest).
import { mount } from 'svelte';
import './probe.css';
import Heute from '../../src/routes/+page.svelte';
import Alle from '../../src/routes/alle/+page.svelte';
import FokusBand from '../../src/lib/components/FokusBand.svelte';

const heute = new Date().toISOString().slice(0, 10);
const plus = (n: number) => {
  const d = new Date(`${heute}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
};
let n = 0;
const a = (title: string, mehr: Record<string, unknown> = {}) => ({ id: `t${++n}`, title, priority: 'mittel', completed: false, ...mehr });

const aufgaben = [
  a('Rückmeldung an den Vermieter', { priority: 'hoch', due_date: plus(-2), defer_count: 3 }),
  a('Angebot für die neue Küche vergleichen und die zwei besten Händler anrufen', {
    priority: 'hoch', due_date: heute, liste_id: 'l2', estimated_minutes: 60,
    unteraufgaben: [{ text: 'Ordner holen', erledigt: true }, { text: 'Preise vergleichen', erledigt: false }],
  }),
  a('Paket zur Post bringen', { due_date: heute, estimated_minutes: 20 }),
  a('Laufschuhe einlaufen', { planned_date: heute, estimated_minutes: 30, priority: 'niedrig' }),
  a('Zahnarzt Termin bestätigen', { planned_date: heute, estimated_minutes: 15, scheduled_start: `${heute}T09:30:00` }),
  a('Müll rausbringen', { completed: true, completed_at: `${heute}T07:40:00`, liste_id: 'l2', turnus_tage: 7 }),
  a('Geschenk für Lena besorgen', { priority: 'hoch', due_date: plus(5) }),
  a('Bad putzen', { due_date: plus(3), liste_id: 'l2', turnus_tage: 14 }),
  a('Winterreifen aufziehen lassen', { due_date: plus(12) }),
  a('Fahrrad aufpumpen', { project_id: 'fahrradtour', estimated_minutes: 30 }),
  a('Keller ausräumen', { liste_id: 'l2', estimated_minutes: 120 }),
  a('Blutwerte besprechen', { liste_id: 'l3' }),
  ...Array.from({ length: 18 }, (_, i) => a(`Erfundene Aufgabe ohne Frist ${i + 1}`, { priority: i % 3 === 0 ? 'niedrig' : 'mittel' })),
];
const listen = [
  { id: 'l1', name: 'Privat', position: 0 },
  { id: 'l2', name: 'Haushalt', position: 1 },
  { id: 'l3', name: 'Gesundheit', position: 2, vertraulich: true },
];
const daten = {
  heute,
  aufgaben,
  listen,
  ziele: [{ id: 'z1', title: 'Eine Runde laufen', date: heute, priority: 'A', status: 'open' }],
  projekte: [{ id: 'fahrradtour', slug: 'fahrradtour', name: 'Fahrradtour' }],
  teilbaum: {},
  tagesbild: {
    capacity: { level: 'geschont', reason: 'kurze Nacht', has_checkin: false },
    free_minutes: 180,
    backlog: [{ todo_id: 't1', title: 'Rückmeldung an den Vermieter', defer_count: 3 }],
  },
  notizenNach: { t2: [{ id: 1, titel: 'Küchenmaße' }] },
  fehler: {},
  geoeffnet: null,
  user: { id: 'probe', email: 'probe@example.invalid', name: 'Probe' },
};

const q = new URLSearchParams(location.search);
const ziel = document.getElementById('app')!;
mount(FokusBand, { target: ziel });
const rahmen = document.createElement('main');
rahmen.className = 'mx-auto max-w-6xl px-4 pt-6 pb-24';
ziel.appendChild(rahmen);
const Seite = q.get('seite') === 'alle' ? Alle : Heute;
mount(Seite as never, { target: rahmen, props: { data: daten, form: null } });
