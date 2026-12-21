/**
 * Ansichtsprobe der Tagesdecke: rendert die Komponente mit echten Decken.
 *
 * Warum es das gibt: die Komponente war typgeprüft (`svelte-check` ohne Fehler)
 * und über die Klartext-Ausgabe des Backends auf der Datenseite abgedeckt, aber
 * nie im Bild zu sehen. Blockhöhen, der Verteilungsbalken und vor allem die
 * Erreichbarkeit der Entfernen-Zone am Handy lassen sich im Quelltext nicht
 * beurteilen.
 *
 * Die Decken kommen aus `kalender/scripts/decke-fixtures.py`, also aus
 * `baue_decke` selbst. Von Hand getippte Beispieldaten zeigen die Verteilung,
 * die man erwartet, und prüfen damit nur das eigene Wunschbild.
 *
 * Aufruf: `pnpm probe` im App-Ordner, dann `?fall=<name>` wählen.
 */
import { mount } from 'svelte';
import Tagesdecke from '../src/lib/Tagesdecke.svelte';
import MonthGrid from '../src/lib/MonthGrid.svelte';
import Gewohnheiten from '../src/lib/Gewohnheiten.svelte';
import EventModal from '../src/lib/EventModal.svelte';
import WeekGrid from '../src/lib/WeekGrid.svelte';
import ZeitStatistik from '../src/lib/ZeitStatistik.svelte';
import JetztDran from '../src/lib/JetztDran.svelte';
import AgendaList from '../src/lib/AgendaList.svelte';
import TerminKarte from '../src/lib/TerminKarte.svelte';
import { projektBaum } from '@saganta/ui';
import fixtures from './decke-fixtures.json';
import './probe.css';

type Fall = keyof typeof fixtures;

const parameter = new URLSearchParams(location.search);
const gewuenscht = parameter.get('fall') as Fall | null;
const fall: Fall =
  gewuenscht && gewuenscht in fixtures ? gewuenscht : ('arbeitstag_fest' as Fall);

const ziel = document.getElementById('probe');
if (!ziel) throw new Error('Kein Einhängepunkt #probe');

// Der Rahmen bildet nach, was das echte Layout um die Komponente legt
// (PageContainer, Abstand, dunkles Thema). Ohne ihn misst man Blockhöhen in
// einer Breite, die es in der App nie gibt.
const rahmen = document.createElement('div');
rahmen.className = 'mx-auto w-full max-w-5xl px-4 py-6';
ziel.appendChild(rahmen);

const kopf = document.createElement('p');
kopf.className = 'mb-3 text-xs text-muted';
kopf.textContent = `Fall: ${fall}`;
rahmen.appendChild(kopf);

const halter = document.createElement('div');
rahmen.appendChild(halter);

const komponente = parameter.get('komponente');
if (komponente === 'monat') {
  kopf.textContent = 'Monat, erfundene Daten';
  const tag = (d: number) => `2026-11-${String(d).padStart(2, '0')}`;
  const typ = (t: string, d: number) => ({
    id: `${t}-${d}`, calendar_id: `daytype-${t}-0000-0000-000000000000`, title: t,
    start: `${tag(d)}T07:00:00`, end: `${tag(d)}T16:00:00`, all_day: false,
  });
  const events = [
    ...[2, 3, 4, 5, 9, 10, 11, 12, 16, 17, 18].map((d) => typ('arbeit', d)),
    ...[19, 20, 26, 27].map((d) => typ('schule', d)),
    { id: 'u', calendar_id: 'daytype-urlaub-0000-0000-000000000000', title: 'Urlaub',
      start: `${tag(23)}T00:00:00`, end: `${tag(25)}T00:00:00`, all_day: true },
    { id: 'f', calendar_id: 'daytype-feiertag-0000-0000-000000000000', title: 'Buß- und Bettag',
      start: `${tag(18)}T00:00:00`, end: `${tag(19)}T00:00:00`, all_day: true },
    { id: 't1', calendar_id: 'system-termine-0000', title: 'Zahnarzt', start: `${tag(10)}T17:30:00`,
      end: `${tag(10)}T18:00:00`, all_day: false },
    { id: 't2', calendar_id: 'system-termine-0000', title: 'Probetermin', start: `${tag(14)}T13:00:00`,
      end: `${tag(14)}T14:00:00`, all_day: false },
  ];
  mount(MonthGrid, {
    target: halter,
    props: { month: '2026-11', today: tag(14), events, calMeta: new Map(), selectedDay: null,
      onSelectDay: () => {}, onSelectEvent: () => {} },
  });
} else if (komponente === 'termin') {
  kopf.textContent = 'Termin-Editor mit Projekt, erfundene Daten';
  const p = (id: number, slug: string, name: string, eltern: number[], kinder: number[]) =>
    ({ id, slug, name, status: 'active', eltern_ids: eltern, kinder_ids: kinder });
  const zeilen = projektBaum([
    p(1, 'spiele', 'Spiele', [], [2, 3]), p(2, 'spiele-dashboard', 'Spiele-Dashboard', [1], []),
    p(3, 'spiele-bot', 'Spiele-Bot', [1, 4], []), p(4, 'discord-bots', 'Discord-Bots', [], [3]),
    p(5, 'probe-webseite', 'Probe-Webseite', [], []),
  ]);
  mount(EventModal, {
    target: halter,
    props: {
      open: true,
      editing: { id: 'e1', title: 'Abend mit Testspielern', start: '2026-11-17T18:00:00', end: '2026-11-17T19:30:00',
        calendar_id: 'system-termine-0000', location: 'Wohnzimmer', projekt: 'spiele-bot' } as never,
      editableCalendars: [{ id: 'system-termine-0000', name: 'Termine' }],
      defaultDate: '2026-11-15', projektZeilen: zeilen,
      projektNamen: Object.fromEntries(zeilen.map((z) => [z.slug, z.name])),
      notizen: [], notizenBasis: 'https://notizen.home.arpa', onClose: () => {},
    } as never,
  });
} else if (komponente === 'termin-neu') {
  kopf.textContent = 'Neuer Termin mit Vorschlägen, erfundene Daten';
  const echt = window.fetch.bind(window);
  window.fetch = (async (eingabe: RequestInfo | URL, init?: RequestInit) => {
    const url = String(eingabe);
    if (url.startsWith('/vorschlaege?art=titel')) {
      return new Response(JSON.stringify({ titel: [
        { title: 'Probetermin Arzt', dauer_min: 45, all_day: false, location: 'Musterpraxis', calendar_id: 'system-termine-0000', projekt: null, reminder_minutes: 60 },
        { title: 'Probe Training', dauer_min: 90, all_day: false, location: 'Testhalle', calendar_id: 'system-termine-0000', projekt: null, reminder_minutes: null },
      ] }));
    }
    if (url.startsWith('/vorschlaege?art=ort')) return new Response(JSON.stringify({ orte: ['Testhalle', 'Musterpraxis'] }));
    return echt(eingabe, init);
  }) as typeof fetch;
  mount(EventModal, {
    target: halter,
    props: {
      open: true, editing: null,
      editableCalendars: [{ id: 'system-termine-0000', name: 'Termine' }],
      defaultDate: '2026-11-15', prefillDate: '2026-11-17', prefillStart: '18:00', prefillEnd: '19:00',
      projektZeilen: [], projektNamen: {}, notizen: [], onClose: () => {},
    } as never,
  });
} else if (komponente === 'woche') {
  kopf.textContent = 'Woche mit Projektmarke und Längengriff, erfundene Daten';
  const tage = [16, 17, 18, 19, 20, 21, 22].map((d) => `2026-11-${d}`);
  const t = (id: string, d: number, von: string, bis: string, titel: string, projekt?: string) => ({
    id, calendar_id: 'system-termine-0000', title: titel, start: `2026-11-${d}T${von}:00`,
    end: `2026-11-${d}T${bis}:00`, all_day: false, projekt,
  });
  mount(WeekGrid, {
    target: halter,
    props: {
      days: tage, today: '2026-11-18', nowMs: null, calMeta: new Map(),
      events: [
        t('a', 16, '09:00', '10:30', 'Probe Planung', 'probe-webseite'),
        t('b', 17, '14:00', '14:30', 'Kurzer Probetermin', 'probe-webseite'),
        t('c', 18, '18:00', '20:00', 'Probe Training'),
        { ...t('m', 20, '22:00', '23:00', 'Probe Spieleabend'), end: '2026-11-21T00:00:00' },
      ],
      projektNamen: { 'probe-webseite': 'Probe-Webseite' },
      ist: [
        { start: '2026-11-16T20:10', ende: '2026-11-16T21:40', minuten: 90, art: 'handy', quelle: 'handy', titel: 'Videoportal' },
        { start: '2026-11-17T07:15', ende: '2026-11-17T07:35', minuten: 20, art: 'lernen', quelle: 'handy', titel: 'Sprachkurs', habit_id: 'h1', habit_name: 'Sprachen' },
        { start: '2026-11-18T18:30', ende: '2026-11-18T19:50', minuten: 80, art: 'handy', quelle: 'handy', titel: 'Homelab' },
        { start: '2026-11-18T23:20', ende: '2026-11-19T00:30', minuten: 70, art: 'spiel', quelle: 'handy', titel: 'Spiele' },
      ],
      onSelectEvent: () => {}, onCreateAt: (tag: string, von: number, bis: number) => console.log('anlegen', tag, von, bis),
      onMoveEvent: (_e: unknown, tg: number, m: number) => console.log('verschieben', tg, m),
      onResizeEvent: (_e: unknown, m: number) => console.log('dehnen', m),
    } as never,
  });
} else if (komponente === 'agenda') {
  kopf.textContent = 'Agenda, erfundene Daten';
  const t = (id: string, d: number, von: string | null, bis: string | null, titel: string, extra = {}) => ({
    id, calendar_id: 'system-termine-0000', title: titel,
    start: von ? `2026-11-${d}T${von}:00` : `2026-11-${d}T00:00:00`,
    end: bis ? `2026-11-${d}T${bis}:00` : `2026-11-${d + 1}T00:00:00`, all_day: !von, ...extra,
  });
  mount(AgendaList, {
    target: halter,
    props: {
      items: [
        { id: 'dt', calendar_id: 'daytype-arbeit-0000-0000-000000000000', title: 'arbeit',
          start: '2026-11-18T07:00:00', end: '2026-11-18T16:00:00', all_day: false },
        t('a', 18, '08:30', '09:00', 'Probe Frühbesprechung'),
        t('b', 18, '12:00', '13:00', 'Mittag mit Probekollegen', { location: 'Kantine Beispielstraße' }),
        t('c', 18, '18:00', '20:00', 'Probe Training', { projekt: 'probe-webseite' }),
        t('d', 19, null, null, 'Probe Ganztag'),
        t('e', 19, '17:00', '18:30', 'Probe Unterricht', { is_recurring_instance: true, id: 'e::2026-11-19' }),
        t('f', 21, '10:00', '23:00', 'Ein sehr langer Probetitel, der in keiner Zeile Platz findet und umbrechen muss'),
        { id: 'u', calendar_id: 'system-termine-0000', title: 'Probe Kurzurlaub', start: '2026-11-17', end: '2026-11-19', all_day: true },
        { ...t('r', 20, '18:00', '18:00', 'Probe Reise'), end: '2026-11-22T10:00:00' },
        { ...t('m', 20, '22:00', '23:00', 'Probe Spieleabend'), end: '2026-11-21T00:00:00' },
      ],
      selectedCalendar: '', calMeta: new Map(), nowMs: Date.parse('2026-11-18T10:00:00'),
      von: '2026-11-18', bis: '2026-11-24', onLoeschen: (_e: unknown, m: string) => console.log('loeschen', m),
      onEdit: () => {}, projektNamen: { 'probe-webseite': 'Probe-Webseite' },
    } as never,
  });
} else if (komponente === 'karte') {
  kopf.textContent = 'Terminkarte, erfundene Daten';
  mount(TerminKarte, {
    target: halter,
    props: {
      ev: { id: 'k::2026-11-19', title: 'Probe Unterricht', start: '2026-11-19T17:00:00', end: '2026-11-19T18:30:00',
        calendar_id: 'system-termine-0000', location: 'Musikschule, Beispielweg 3', recurrence_rule: 'FREQ=WEEKLY;BYDAY=TH',
        activity_type: 'hobby', reminder_minutes: 30, description: 'Noten für das Probestück mitbringen.',
        is_recurring_instance: true } as never,
      heute: '2026-11-18', kalenderName: 'Termine', farbe: '#7c8cff',
      notizen: [], notizenBasis: 'https://notizen.home.arpa',
      onSchnellgriff: () => {}, onBearbeiten: () => {}, onLoeschen: () => {}, onClose: () => {},
    } as never,
  });
} else if (komponente === 'gewohnheiten') {
  kopf.textContent = 'Gewohnheiten, erfundene Daten';
  mount(Gewohnheiten, {
    target: halter,
    props: {
      fortschritt: [
        { habit_id: 'a', name: 'Lesen', color: '#4a9eff', target_hours: 2, completed_hours: 0.5 },
        { habit_id: 'b', name: 'Sport', color: '#3ec98a', target_hours: 1.5, completed_hours: 1.5 },
        { habit_id: 'c', name: 'Gitarre', color: '#a77bf3', target_hours: 3, completed_hours: 1.25 },
      ],
      sitzungen: [],
      heute: '2026-11-18',
    },
  });
} else if (komponente === 'zeit') {
  kopf.textContent = 'Zeit, erfundene Daten';
  const t = (name: string, minuten: number, vorwoche_minuten: number) => ({ name, minuten, vorwoche_minuten });
  mount(ZeitStatistik, {
    target: halter,
    props: {
      woche: '2027-W10',
      fehler: null,
      statistik: {
        woche: '2027-W10', von: '2027-03-08', bis: '2027-03-14', vorwoche: '2027-W09',
        minuten: 715, vorwoche_minuten: 540,
        arten: [
          { art: 'lernen', name: 'Lernen', minuten: 320, vorwoche_minuten: 180,
            taetigkeiten: [t('Probe-Lernziel A', 240, 120), t('Probe-Lernziel B', 80, 60)] },
          { art: 'spiel', name: 'Spielen', minuten: 245, vorwoche_minuten: 300,
            taetigkeiten: [t('Probe-Spiel', 245, 300)] },
          { art: 'gewohnheit', name: 'Gewohnheit', minuten: 150, vorwoche_minuten: 60,
            taetigkeiten: [t('Probe-Sport', 90, 60), t('Probe-Lesen mit einem sehr langen Namen, der umbrechen muss', 60, 0)] },
        ],
        ziele: [
          { habit_id: 'a', name: 'Probe-Lernziel A', farbe: '#4a9eff', art: 'lernen', ziel_minuten: 300,
            geplant_minuten: 360, liegen_geblieben_minuten: 60, getan_minuten: 240, vorwoche_getan_minuten: 120 },
          { habit_id: 'b', name: 'Probe-Sport', farbe: '#3ec98a', art: 'sport', ziel_minuten: 90,
            geplant_minuten: 90, liegen_geblieben_minuten: 0, getan_minuten: 90, vorwoche_getan_minuten: 60 },
          { habit_id: 'c', name: 'Probe-Lesen', farbe: null, art: 'lesen', ziel_minuten: 120,
            geplant_minuten: 0, liegen_geblieben_minuten: 0, getan_minuten: 60, vorwoche_getan_minuten: 0 },
        ],
      },
    },
  });
} else if (komponente === 'jetzt' || komponente === 'jetzt-timer') {
  kopf.textContent = 'Jetzt dran, erfundene Daten';
  mount(JetztDran, {
    target: halter,
    props: {
      timer: komponente === 'jetzt-timer'
        ? { id: 't', titel: 'Probe-Brettspiel', art: 'erholung', seit: new Date(Date.now() - 25 * 60_000).toISOString().slice(0, 16), bezug_typ: null, bezug_id: null }
        : null,
      belege: [], termine: [], sitzungen: [],
      gewohnheiten: [
        { habit_id: 'a', name: 'Probe-Lesen', target_hours: 2, completed_hours: 0.5 },
        { habit_id: 'b', name: 'Probe-Sport', target_hours: 1.5, completed_hours: 1.5 },
      ],
      fehler: null,
    },
  });
} else mount(Tagesdecke, {
  target: halter,
  props: {
    decke: fixtures[fall],
    beschaeftigt: false,
    // Die Rückrufe schreiben nur ins Protokoll. Ein echter Aufruf gehört nicht
    // in eine Ansichtsprobe, und ein Fehler darin sähe im Bild wie ein
    // Layoutfehler aus.
    onFestschreiben: () => console.log('festschreiben'),
    onNeuOrdnen: (r: string[]) => console.log('neu ordnen', r),
    onVerwerfen: (id: string) => console.log('verwerfen', id),
    onTagWechsel: (d: string) => console.log('tag wechsel', d),
  },
});
