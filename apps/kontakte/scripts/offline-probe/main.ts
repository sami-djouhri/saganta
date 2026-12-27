// Liste, Neu, Papierkorb und ein Kontakt, alles erfunden.
// ?seite=liste|liste-waehlen|liste-verschoben|neu|papierkorb|kontakt
import { mount } from 'svelte';
import Probe from './Probe.svelte';
import Liste from '../../src/routes/+page.svelte';
import Neu from '../../src/routes/neu/+page.svelte';
import Papierkorb from '../../src/routes/papierkorb/+page.svelte';
import Einzeln from '../../src/routes/k/[id]/+page.svelte';

const jetzt = new Date().toISOString();
let n = 0;
const k = (name: string, mehr: Record<string, unknown> = {}) => ({
  id: `k${++n}`, name, telefon: null, email: null, adresse: null, geburtstag: null, jahrestage: [],
  gruppe: null, termine: [], notiz: null, herkunft: null, lat: null, lon: null, ort_stand: null,
  ort_genauigkeit: null, chiffre: null, spiegel: [], privat: false, telefone: [], emails: [], adressen: [],
  links: [], beziehungen: [], felder_stand: 2, bild_stand: null, geloescht_am: null,
  erstellt_am: jetzt, geaendert_am: jetzt, ...mehr,
});
const kontakte = [
  k('Anna Beispiel', { gruppe: 'Familie', telefon: '+49 30 1234567', email: 'anna@example.invalid', geburtstag: '1988-03-14',
    telefone: [{ art: 'mobil', wert: '+49 30 1234567' }, { art: 'arbeit', wert: '+49 30 7654321' }],
    emails: [{ art: 'privat', wert: 'anna@example.invalid' }], adresse: 'Musterweg 1, 10115 Berlin',
    adressen: [{ art: 'wohnung', wert: 'Musterweg 1, 10115 Berlin' }], notiz: 'Mag Kräutertee, keine Nüsse.' }),
  k('Bernd Erfunden', { gruppe: 'Arbeit', email: 'bernd@example.invalid', emails: [{ art: 'arbeit', wert: 'bernd@example.invalid' }] }),
  k('Carla Probe', { gruppe: 'Freunde', geburtstag: '1990-12-24', telefon: '+49 89 555000', telefone: [{ art: 'mobil', wert: '+49 89 555000' }] }),
  k('Dieter Platzhalter mit einem sehr langen Namen, der umbrechen muss', { gruppe: 'Nachbarschaft' }),
  k('Eva Muster', { privat: true, chiffre: 'erfunden' }),
  ...Array.from({ length: 12 }, (_, i) => k(`Erfundener Kontakt ${i + 1}`, { gruppe: i % 2 ? 'Freunde' : 'Verein' })),
];
const anstehend = [
  { kontakt_id: 'k3', name: 'Carla Probe', art: 'geburtstag', bezeichnung: 'Geburtstag', datum: '1990-12-24', in_tagen: 5, zahl: 36 },
  { kontakt_id: 'k1', name: 'Anna Beispiel', art: 'jahrestag', bezeichnung: 'Hochzeitstag', datum: '2015-01-02', in_tagen: 14, zahl: 11 },
];
const gruppen = ['Arbeit', 'Familie', 'Freunde', 'Nachbarschaft', 'Verein'];
const user = { id: 'probe', email: 'probe@example.invalid', name: 'Probe' };

const seiten: Record<string, [unknown, Record<string, unknown>]> = {
  liste: [Liste, { kontakte, anstehend, gruppen, kalenderAktuell: true, fehler: null }],
  neu: [Neu, { gruppen }],
  papierkorb: [Papierkorb, { kontakte: [k('Gelöschter Kontakt', { geloescht_am: jetzt })], geloescht: null, fehler: null }],
  kontakt: [Einzeln, {
    kontakt: kontakte[0], gruppen, alle: kontakte, terminsuche: null, funde: null,
    notizen: [{ id: 1, titel: 'Geschenkideen', ausschnitt: 'Buch, Tee, Kinokarten' }],
    projekte: { liste: [{ id: 1, slug: 'umzug', name: 'Umzug', status: 'aktiv', rolle: 'Helferin' }], stumm: false },
  }],
};
seiten['liste-waehlen'] = seiten.liste;
seiten['liste-verschoben'] = seiten.liste;
const name = new URLSearchParams(location.search).get('seite') ?? 'liste';
const [Seite, daten] = seiten[name] ?? seiten.liste;
// Massenaktion: Ergebnis der Server-Aktion mit Rueckgaengig-Knopf.
const form = name === 'liste-verschoben' ? { verschoben: ['k2', 'k3'] } : null;
mount(Probe, { target: document.getElementById('app')!, props: { Seite, daten, form, layout: { user, host: 'kontakte.home.arpa' } } });
// messen.mjs klickt nicht: den Waehlmodus mit zwei Haken stellt die Probe selbst her.
if (name === 'liste-waehlen') {
  setTimeout(() => {
    [...document.querySelectorAll('button')].find((b) => b.textContent?.includes('Auswählen'))?.click();
    setTimeout(() => {
      document.querySelectorAll<HTMLInputElement>('ul input[type=checkbox]').forEach((c, i) => { if (i === 1 || i === 2) c.click(); });
    }, 50);
  }, 50);
}
