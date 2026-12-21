// Tagebuch offline mit erfundenen Daten. ?seite=einrichten|zu|offen
// "offen" legt einen frisch erzeugten Schluessel in den Tresor-Zustand; es
// gibt keinen Eintrag, die Schreibflaeche ist leer (nichts wird entschluesselt).
import { mount } from 'svelte';
import Probe from './Probe.svelte';
import Start from '../../src/routes/+page.svelte';
import { oeffnen } from '../../src/lib/tresor.svelte';

const heute = new Date().toISOString().slice(0, 10);
const jahr = Number(heute.slice(0, 4));
const user = { id: 'probe', email: 'probe@example.invalid', name: 'Probe' };
const pakete = { kdf: 'PBKDF2-SHA256', kdf_iterationen: 600000, salz_passphrase: 'AA', wrap_passphrase: 'AA', wrap_passphrase_iv: 'AA',
  salz_wiederherstellung: 'AA', wrap_wiederherstellung: 'AA', wrap_wiederherstellung_iv: 'AA' };
const tage = Array.from({ length: 40 }, (_, i) => {
  const d = new Date(Date.UTC(jahr, 0, 1 + i * 7));
  return { datum: d.toISOString().slice(0, 10), zeichen: 200 + i * 37, geaendert_am: d.toISOString() };
}).filter((t) => t.datum <= heute);
const q = new URLSearchParams(location.search).get('seite') ?? 'zu';
const daten = {
  heute, tag: heute, jahr, tresorVorhanden: q !== 'einrichten', tresor: q === 'einrichten' ? null : pakete,
  eintrag: null, tage,
  kontext: { tagestyp: 'arbeit', termine: [{ titel: 'Erfundener Termin', von: '10:00', bis: '11:00', ganztags: false }] },
};
const ziel = document.getElementById('app')!;
const zeigen = () =>
  mount(Probe, { target: ziel, props: { Seite: Start, daten, layout: { user, host: 'tagebuch.home.arpa' } } });
if (q === 'offen') {
  crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']).then((dek) => {
    oeffnen(dek, pakete as never);
    zeigen();
  });
} else zeigen();
