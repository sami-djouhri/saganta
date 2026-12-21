// Shell offline mit erfundenen Daten. ?seite=start|login|konto|einstellungen|apps
import { mount } from 'svelte';
import Probe from './Probe.svelte';
import Start from '../../src/routes/+page.svelte';
import Login from '../../src/routes/login/+page.svelte';
import Konto from '../../src/routes/konto/+page.svelte';
import Einstellungen from '../../src/routes/settings/+page.svelte';
import Apps from '../../src/routes/apps/+page.svelte';
import { appsFallback } from '../../src/lib/apps';
import { downloadsFuer } from '../../src/lib/catalog';

const host = 'shell.home.arpa';
const heute = new Date().toISOString().slice(0, 10);
const user = { id: 'probe', sub: 'probe', email: 'probe@example.invalid', name: 'Probe' };
const settings = { theme: 'auto', locale: 'de-DE', pinned_apps: ['aufgaben', 'kalender'] };
const apps = appsFallback(host).map((a, i) => ({ ...a, pinned: settings.pinned_apps.includes(a.id), badge: i === 1 ? '3' : undefined }));
const release = (app: string, versionName: string) => ({ app, platform: 'android', versionName, versionCode: 12,
  apkUrl: `${app}.apk`, sha256: 'a'.repeat(64), size: 14_200_000, changelog: 'Erfundene Neuerung.', publishedAt: `${heute}T08:00:00Z` });

const seiten: Record<string, [unknown, Record<string, unknown>, unknown]> = {
  start: [Start, {
    apps, isOwner: true, failures: {},
    briefing: { date: heute, open_points: [{ id: 'p1', title: 'Erfundener offener Punkt', severity: 'soft' }],
      calendar: [{ id: 'c1', title: 'Erfundener Termin', start: `${heute}T10:00:00`, end: `${heute}T11:00:00` }] },
    briefkastenStats: { total: 40, active: 3, archived: 37, pending_ocr: 0 },
    aufgaben: { offen: 4, ueberfaellig: 1, titel: ['Rückmeldung an den Vermieter', 'Paket zur Post bringen'] },
    notizen: { anzahl: 128 },
  }, user],
  login: [Login, { next: '/', captchaEnabled: false, resetDone: false, verified: false, initialMode: 'login', signupOffen: false }, null],
  konto: [Konto, { loeschantrag: null, freigegeben: true, konto: { email: user.email, name: user.name } }, user],
  einstellungen: [Einstellungen, { settings }, user],
  apps: [Apps, { releases: { android: { aufgaben: release('aufgaben', '0.12.0'), kalender: release('kalender', '1.4.2') } },
    apps: downloadsFuer(host) }, user],
};
const [Seite, daten, nutzer] = seiten[new URLSearchParams(location.search).get('seite') ?? 'start'] ?? seiten.start;
mount(Probe, { target: document.getElementById('app')!, props: { Seite, daten, layout: { user: nutzer, settings } } });
