import { mount } from 'svelte';
import Liste from '../../src/routes/+page.svelte';
import NotizSeite from '../../src/routes/notiz/[id]/+page.svelte';
import NetzSeite from '../../src/routes/netz/+page.svelte';
import SichtLeiste from '../../src/lib/components/SichtLeiste.svelte';
import { tresor } from '../../src/lib/sicht/tresor.svelte';

const jetzt = Date.now();
const vor = (min: number) => new Date(jetzt - min * 60000).toISOString().replace('Z', '');

const buecher = [
  { id: 1, name: 'Haus', farbe: null, sortierung: 0, anzahl_notizen: 342 },
  { id: 2, name: 'Homelab', farbe: null, sortierung: 1, anzahl_notizen: 418 },
  { id: 3, name: 'Garten', farbe: null, sortierung: 2, anzahl_notizen: 97 },
  { id: 4, name: 'Küche', farbe: null, sortierung: 3, anzahl_notizen: 63 },
];

function notiz(id: number, titel: string, min: number, extra: Record<string, unknown> = {}) {
  return {
    id, titel, ausschnitt: '', tags: [], notizbuch_id: null, angeheftet: false, archiviert: false,
    anzahl_anhaenge: 0, anzahl_verknuepfungen: 0, anzahl_freigaben: 0,
    erstellt_am: vor(min), geaendert_am: vor(min), aufgaben_offen: 0, aufgaben_erledigt: 0, ...extra,
  };
}

const notizen = [
  notiz(1, 'Heizungswartung Herbst', 7, { angeheftet: true, notizbuch_id: 1, tags: ['heizung'], aufgaben_offen: 1, aufgaben_erledigt: 1, anzahl_anhaenge: 1 }),
  notiz(2, 'Backup-Rückspielprobe Ablauf', 60, { angeheftet: true, notizbuch_id: 2, aufgaben_offen: 3, aufgaben_erledigt: 2 }),
  notiz(3, 'Tomatensorten 2027', 120, { notizbuch_id: 3, tags: ['saat'] }),
  notiz(4, 'Zertifikate erneuern, Schritte', 26 * 60, { notizbuch_id: 2, tags: ['tls'], aufgaben_offen: 3 }),
  notiz(5, 'Regal Keller ausmessen', 3 * 24 * 60, { notizbuch_id: 1, aufgaben_erledigt: 2 }),
  notiz(6, 'Router Firmware Notizen', 4 * 24 * 60, { notizbuch_id: 2, tags: ['netz'] }),
  ...Array.from({ length: 30 }, (_, i) => notiz(100 + i, `Notiz aus dem Vormonat ${i + 1}`, (35 + i) * 24 * 60, { notizbuch_id: (i % 4) + 1 })),
  ...Array.from({ length: 12 }, (_, i) => notiz(200 + i, `Alte Notiz ${i + 1}`, (120 + i * 9) * 24 * 60, { notizbuch_id: 4 })),
];

const listeDaten = {
  notizen, notizbuecher: buecher, tags: ['heizung', 'saat', 'tls', 'netz'], suche: '', notizbuch: null,
  gewaehlteTags: [], hat: [], sortierung: '', archivierte: false, projekte: [], projekt: '', projektName: '',
  nurDieses: false, unterprojekte: 0, user: { id: 'probe', email: 'probe@example.invalid', name: 'Probe' },
};

const notizDaten = {
  notiz: {
    id: 1, titel: 'Heizungswartung Herbst', tags: ['heizung', 'wartung'], notizbuch_id: 1, angeheftet: true, archiviert: false,
    inhalt: 'Vorlauf auf **48 Grad** gesenkt, Pumpe läuft jetzt bedarfsgeführt. Druck war an der unteren Grenze, beim nächsten Mal das Ausdehnungsgefäß mitprüfen.',
    erstellt_am: vor(9000), geaendert_am: vor(7), anhaenge: [], freigaben: [],
    aufgaben_offen: 0, aufgaben_erledigt: 2,
    verknuepfungen: [
      { id: 1, typ: 'aufgabe', ref: 'a1', label: 'Ausdehnungsgefäß prüfen lassen', erstellt_am: vor(100), stand: 'erledigt' },
      { id: 2, typ: 'aufgabe', ref: 'a2', label: 'Wartungstermin buchen', erstellt_am: vor(100), stand: 'erledigt' },
      { id: 3, typ: 'aufgabe', ref: 'a3', label: 'Alte Aufgabe von früher', erstellt_am: vor(100), stand: 'fehlt' },
      { id: 4, typ: 'termin', ref: 't1', label: 'Monteur Do 10:00', erstellt_am: vor(100), stand: null },
    ],
  },
  notizbuecher: buecher, kannAufgabe: true, freigabeBasis: 'https://notizen.example.invalid/n',
  netz: { verbunden: [], erwaehnt_in: [], verweist_auf: [] }, staende: [], stand: null,
  user: listeDaten.user,
};

const privatKlar: Record<string, { titel: string; inhalt: string; tags: string[] }> = {
  'c-1': { titel: 'Arzttermin Nachbereitung', inhalt: 'Werte gut, in drei Monaten wieder. [[Heizungswartung Herbst]]', tags: ['gesundheit'] },
  'c-2': { titel: 'Geschenkideen Dezember', inhalt: '- Buch\n- Werkzeugkasten', tags: ['familie'] },
};
const privatNotizen = [
  notiz(901, '', 15, { privat: true, chiffre: 'c-1', angeheftet: true }),
  notiz(902, '', 200, { privat: true, chiffre: 'c-2', notizbuch_id: 1 }),
];
const buecherSicht = buecher.map((b) => (b.name === 'Homelab' ? { ...b, gemeinsam: true } : b));
const listeSicht = { ...listeDaten, notizen: [...privatNotizen, ...notizen], notizbuecher: buecherSicht, privatKandidaten: [] };
const notizPrivat = {
  ...notizDaten,
  notizbuecher: buecherSicht,
  notiz: { ...notizDaten.notiz, id: 901, titel: '', inhalt: '', tags: [], notizbuch_id: null, privat: true, chiffre: 'c-1', herkunft: null },
};

function netzDaten() {
  const namen = [
    'Projekt Lichtorgel', 'Bauteile Lichtorgel', 'Schaltplan v2', 'Lötstation', 'Einkauf Elektronik',
    'Reise Nordsee', 'Packliste', 'Fähre buchen', 'Unterkunft Sylt', 'Wetter prüfen',
    'Tomatensorten 2027', 'Hochbeet bauen', 'Kompost', 'Saatgut tauschen',
    'Leseliste', 'Rezept Linsensuppe', 'Idee Vogelhaus', 'Steuer 2026', 'Fahrrad Wartung',
    'Heizungswartung Herbst', 'Router Firmware Notizen', 'Zertifikate erneuern, Schritte',
  ];
  const buchVon = (i: number) => (i < 5 ? 2 : i < 10 ? null : i < 14 ? 3 : i < 19 ? null : 1);
  const tagsVon = (i: number) => (i < 5 ? ['elektronik'] : i < 10 ? ['reise'] : i < 14 ? ['garten', 'saat'] : i === 19 ? ['heizung'] : []);
  const knoten = namen.map((titel, i) => ({
    id: i + 1, titel, notizbuch_id: buchVon(i), archiviert: false, angeheftet: i === 0,
    grad: 0, offene_verweise: 0, tags: tagsVon(i),
  }));
  const kanten: { a: number; b: number; art: 'verbunden' | 'text' }[] = [
    { a: 1, b: 2, art: 'verbunden' }, { a: 1, b: 3, art: 'text' }, { a: 2, b: 5, art: 'text' },
    { a: 3, b: 4, art: 'verbunden' }, { a: 2, b: 3, art: 'verbunden' }, { a: 6, b: 7, art: 'verbunden' },
    { a: 6, b: 8, art: 'text' }, { a: 6, b: 9, art: 'text' }, { a: 9, b: 10, art: 'verbunden' },
    { a: 7, b: 10, art: 'text' }, { a: 11, b: 12, art: 'text' }, { a: 12, b: 13, art: 'verbunden' },
    { a: 11, b: 14, art: 'text' }, { a: 20, b: 21, art: 'text' }, { a: 21, b: 22, art: 'verbunden' },
  ];
  for (const k of kanten) {
    knoten[k.a - 1]!.grad++;
    knoten[k.b - 1]!.grad++;
  }
  const offene = [
    { von: 3, titel: 'Netzteil 12 V' }, { von: 4, titel: 'Netzteil 12 V' }, { von: 11, titel: 'Mischkultur' },
  ];
  for (const o of offene) knoten[o.von - 1]!.offene_verweise++;
  const fokus = Number(new URLSearchParams(location.search).get('fokus')) || null;
  return {
    netz: { knoten, kanten, offene }, archivierte: false, fokus, tiefe: fokus ? 2 : 0,
    notizbuecher: [
      { id: 1, name: 'Haus', farbe: null, sortierung: 0, anzahl_notizen: 3 },
      { id: 2, name: 'Werkstatt', farbe: '#0891B2', sortierung: 1, anzahl_notizen: 5 },
      { id: 3, name: 'Garten', farbe: '#059669', sortierung: 2, anzahl_notizen: 4 },
    ],
    user: listeDaten.user, host: 'notizen.home.arpa',
  };
}

export function seiteMounten(seite: string, ziel: HTMLElement) {
  if (seite === 'netz') {
    mount(NetzSeite as never, { target: ziel, props: { data: netzDaten() } as never });
    return;
  }
  const sicht = seite.endsWith('-sicht') || seite.endsWith('-privat') || seite.endsWith('-gesperrt');
  if (sicht) {
    const leiste = document.createElement('div');
    leiste.className = 'mb-4 flex flex-col gap-2';
    ziel.before(leiste);
    mount(SichtLeiste as never, { target: leiste, props: { host: 'notizen.home.arpa' } as never });
  }
  const istNotiz = seite.startsWith('notiz');
  const daten = istNotiz ? (sicht ? notizPrivat : notizDaten) : sicht ? listeSicht : { ...listeDaten, privatKandidaten: [] };
  mount((istNotiz ? NotizSeite : Liste) as never, { target: ziel, props: { data: daten, form: null } as never });
  if (seite.endsWith('-sicht') || seite.endsWith('-privat')) {
    setTimeout(() => {
      tresor.zustand = 'offen';
      Object.assign(tresor.klar, privatKlar);
    }, 300);
  }
}
