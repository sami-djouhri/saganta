// Nachrichten offline mit erfundenen Daten. ?seite=stories|artikel|briefing|quellen|einstellungen
import { mount } from 'svelte';
import Probe from './Probe.svelte';
import Start from '../../src/routes/+page.svelte';
import Briefing from '../../src/routes/briefing/+page.svelte';
import Quellen from '../../src/routes/quellen/+page.svelte';
import Einstellungen from '../../src/routes/einstellungen/+page.svelte';

const heute = new Date().toISOString().slice(0, 10);
const jetzt = new Date().toISOString();
const themen_namen = { politik: 'Politik', technik: 'Technik', region: 'Region', wissenschaft: 'Wissenschaft' };
const profil = {
  themen: Object.fromEntries(Object.keys(themen_namen).map((t, i) => [t, { app: true, briefing: i < 2 }])),
  themen_namen,
};
let n = 0;
const art = (titel: string, mehr: Record<string, unknown> = {}) => ({
  id: ++n, titel, quelle: ['Erfundene Zeitung', 'Probe-Rundschau', 'Beispiel-Kurier'][n % 3], url: `https://example.invalid/a${n}`,
  kurztext: 'Ein erfundener Anrisstext mit zwei Sätzen. Er steht nur hier, damit die Zeile die Höhe eines echten Artikels hat.',
  erschienen: jetzt, story_id: null, themen: ['technik'], wohnort: null, rang: 0.8, warum: ['Thema Technik'],
  gelesen: false, gemerkt: false, daumen: 0, ...mehr,
});
const stories = [
  { story_id: 1, titel: 'Erfundene Meldung: Stadtrat beschließt neuen Radweg entlang des Flusses', kurztext: 'Drei Quellen berichten übereinstimmend.',
    themen: ['region', 'politik'], wohnort: 'Musterstadt', quellen_zahl: 3, rang: 0.95, warum: ['Wohnort', 'Thema Politik'], gelesen: false,
    artikel: [art('Radweg am Fluss kommt', { story_id: 1, themen: ['region'] }), art('Stadtrat stimmt zu', { story_id: 1, gelesen: true })] },
  { story_id: 2, titel: 'Probe-Satellit erreicht seine Umlaufbahn', kurztext: null, themen: ['wissenschaft'], wohnort: null, quellen_zahl: 1,
    rang: 0.7, warum: ['Thema Wissenschaft'], gelesen: true, artikel: [art('Satellit im Orbit', { story_id: 2, gemerkt: true, daumen: 1 })] },
  ...Array.from({ length: 6 }, (_, i) => ({ story_id: 10 + i, titel: `Erfundene Story ${i + 1} mit einem mittellangen Titel`, kurztext: 'Kurzer Anriss.',
    themen: ['technik'], wohnort: null, quellen_zahl: 2, rang: 0.5, warum: [], gelesen: i % 2 === 0, artikel: [art(`Artikel zu Story ${i + 1}`)] })),
];
const artikel = stories.flatMap((s) => s.artikel);
const quelle = (name: string, status: string, mehr: Record<string, unknown> = {}) => ({
  id: ++n, name, url: `https://example.invalid/${n}.xml`, feed_type: 'rss', category: 'technik', weight: 1, is_local: false,
  is_active: status !== 'inactive', max_age_hours: null, article_count: status === 'empty' ? 0 : 120, latest_fetched_at: jetzt,
  days_since_latest: status === 'stale' ? 9 : 0, status, ...mehr,
});
const item = (title: string, tags: string[]) => ({ id: ++n, title, link: `https://example.invalid/b${n}`, source: 'Erfundene Zeitung',
  source_slug: 'erfunden', summary: 'Zwei Sätze erfundene Zusammenfassung. Nichts davon ist passiert.', published_at: jetzt, tags, read: false, bookmarked: false });
const briefingProfil = { enabled: true, interests: [{ tag: 'technik', weight: 1 }], free_topics: ['Raumfahrt'], feed_optout: [], length: 'kurz',
  audio_enabled: true, voice: 'victoria', delivery_time: '06:30', weather_lat: null, weather_lon: null, weather_place: 'Musterstadt' };

const user = { id: 'probe', email: 'probe@example.invalid', name: 'Probe' };
const filter = (ansicht: string) => ({ ansicht, thema: '', gemerkt: false, ungelesen: false });
const seiten: Record<string, [unknown, Record<string, unknown>]> = {
  stories: [Start, { filter: filter('stories'), profil, stories, artikel: [], gesamt: stories.length, fehler: '' }],
  artikel: [Start, { filter: filter('artikel'), profil, stories: [], artikel, gesamt: artikel.length, fehler: '' }],
  briefing: [Briefing, {
    configured: true, interests: [{ tag: 'technik', label: 'Technik' }, { tag: 'politik', label: 'Politik' }], profile: briefingProfil,
    delivery: { feed_url: null, json_url: null, webhook_url: null, webhook_configured: false },
    plan: { plan: 'voll', features: {}, voll: true, voller_umfang: [] },
    today: { date: heute, has_audio: true, audio_mime: 'audio/mpeg', content: {
      date: heute, generated_at: jetzt, top_story: item('Erfundene Topmeldung des Tages', ['technik']),
      top_items: [item('Zweite erfundene Meldung', ['politik'])],
      sections: [{ tag: 'technik', label: 'Technik', items: [item('Probe-Gerät vorgestellt', ['technik']), item('Neue Fassung erschienen', ['technik'])] }],
      item_count: 4, spoken_text: 'Guten Morgen.',
      weather: { place: 'Musterstadt', code: 3, text: 'bewölkt', temp_min: 2, temp_max: 7, precipitation_mm: 0.4, precipitation_probability: 30, sunrise: '08:14', sunset: '16:21' },
      day: { day_type: 'arbeit', events: [{ title: 'Erfundener Termin', start: `${heute}T10:00:00`, all_day: false }], goals: [{ title: 'Laufen' }], sessions: [], tomorrow: null },
    } },
    history: [{ date: heute, item_count: 4, has_audio: true, top_title: 'Erfundene Topmeldung des Tages' }],
    viewedDate: '',
  }],
  quellen: [Quellen, { quellen: [quelle('Verstummte Quelle', 'stale'), quelle('Leere Quelle', 'empty'), quelle('Erfundene Zeitung', 'ok'),
    quelle('Abgeschaltete Quelle', 'inactive')], leer: 1, verstummt: 1 }],
  einstellungen: [Einstellungen, { profil: { ...profil, gewichte: { 'thema:technik': 0.4, 'quelle:erfunden': -0.2 }, im_haushalt: true,
    briefing_minuten: 5, briefing_zeiten: { mo: '06:30' } }, admin: true, fehler: '' }],
};
const [Seite, daten] = seiten[new URLSearchParams(location.search).get('seite') ?? 'stories'] ?? seiten.stories;
mount(Probe, { target: document.getElementById('app')!, props: { Seite, daten, layout: { user, host: 'news.home.arpa' } } });
