import { mount } from 'svelte';
import ProjektzeitWoche from '../src/lib/ProjektzeitWoche.svelte';
import './probe.css';

const p = (id: number, slug: string, name: string, budget: number, verplant: number, geleistet: number) => ({
  id, slug, name, budget_min: budget, verplant_min: verplant, geleistet_min: geleistet,
  frei_min: Math.max(budget - verplant, 0),
});

const ziel = document.getElementById('probe')!;
ziel.className = 'mx-auto max-w-5xl space-y-4 p-4';
for (const fehlt of [false, true]) {
  const rahmen = document.createElement('div');
  ziel.appendChild(rahmen);
  mount(ProjektzeitWoche, {
    target: rahmen,
    props: {
      budget: {
        projekte: [
          p(1, 'probe-webseite', 'Probe-Webseite', 180, 60, 30),
          p(2, 'spiele-dashboard', 'Spiele-Dashboard mit einem langen Namen', 120, 110, 90),
          p(3, 'garten', 'Garten', 60, 150, 150),
        ],
        termine_fehlen: fehlt,
        aufgaben_fehlen: false,
      },
      onEinplanen: (x: { name: string }) => console.log('einplanen', x.name),
    },
  });
}
