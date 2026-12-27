import { mount } from 'svelte';
import YearGrid from '../src/lib/YearGrid.svelte';
import RueckblickKarte from '../src/lib/RueckblickKarte.svelte';
import type { KalenderEvent } from '../src/lib/kalender-bff';
import './probe.css';

const fall = new URLSearchParams(location.search).get('rueckblick') ?? 'voll';
const voll = {
  date: '2026-12-04',
  what_went_well: 'Probeeintrag: lange Runde gelaufen, danach ruhig gelesen und den Abend frei gehalten.',
  blockers: 'Probe: zu spaet angefangen',
  carry_over_to_tomorrow: null,
  energy_level: 'medium',
};
window.fetch = (async (_u: RequestInfo | URL, init?: RequestInit) => {
  if (init?.method === 'PUT') return new Response(init.body as string, { status: 200 });
  return new Response(JSON.stringify(fall === 'voll' ? voll : null), { status: 200 });
}) as typeof fetch;

let n = 0;
const ev = (e: Partial<KalenderEvent>): KalenderEvent => ({ id: `p${n++}`, title: 'Probetermin', ...e }) as KalenderEvent;
const events: KalenderEvent[] = [];
for (let m = 1; m <= 12; m++) {
  const mm = String(m).padStart(2, '0');
  for (const d of [3, 8, 9, 17, 22, 28]) {
    events.push(ev({ start: `2026-${mm}-${String(d).padStart(2, '0')}T10:00:00`, end: `2026-${mm}-${String(d).padStart(2, '0')}T11:00:00` }));
  }
  // Arbeitstage Mo-Mi als Tagestyp
  for (let d = 1; d <= 28; d++) {
    const tag = `2026-${mm}-${String(d).padStart(2, '0')}`;
    const wt = new Date(`${tag}T12:00:00Z`).getUTCDay();
    if (wt >= 1 && wt <= 3) events.push(ev({ all_day: true, start: tag, end: tag, calendar_id: 'daytype-arbeit-probe' }));
  }
}
events.push(ev({ all_day: true, start: '2026-07-13', end: '2026-07-25', calendar_id: 'daytype-urlaub-probe' }));
events.push(ev({ all_day: true, start: '2026-10-05', end: '2026-10-09', calendar_id: 'daytype-schule-probe' }));
events.push(ev({ all_day: true, start: '2026-12-25', end: '2026-12-26', title: 'Probe-Feiertag', calendar_id: 'daytype-feiertag-probe' }));
events.push(ev({ all_day: true, start: '2026-01-01', end: '2026-01-02', title: 'Probe-Neujahr', calendar_id: 'daytype-feiertag-probe' }));

const ziel = document.getElementById('probe')!;
ziel.className = 'mx-auto max-w-6xl space-y-6 p-4';
const jahr = document.createElement('div');
const karte = document.createElement('div');
karte.className = 'max-w-sm rounded-xl border border-accent-500/30 p-4';
ziel.append(jahr, karte);
mount(YearGrid, {
  target: jahr,
  props: { jahr: 2026, today: '2026-12-05', events, selectedDay: '2026-12-04', onSelectDay: (d: string) => console.log('tag', d) },
});
mount(RueckblickKarte, { target: karte, props: { tag: '2026-12-04' } });
if (fall === 'offen') setTimeout(() => (document.querySelector('.max-w-sm button') as HTMLButtonElement | null)?.click(), 300);
