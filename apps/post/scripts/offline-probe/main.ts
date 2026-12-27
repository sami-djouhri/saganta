import { mount } from 'svelte';
import Probe from './Probe.svelte';
import Start from '../../src/routes/+page.svelte';

const heute = new Date().toISOString().slice(0, 10);
const tags = [{ id: 1, name: 'Steuer', color: '#c08a3e' }, { id: 2, name: 'Versicherung', color: null }];
let n = 0;
const brief = (title: string, mehr: Record<string, unknown> = {}) => ({
  source: 'letter', id: `letter-${++n}`, rawId: n, title, from: 'Erfundene Behörde', date: heute, unread: false, starred: false,
  preview: 'Erfundene Zusammenfassung: Bitte bis Monatsende antworten. Nichts davon ist echt.', category: 'Behörde', fileCount: 2, ...mehr,
});
const items = [
  brief('Bescheid über die erfundene Grundsteuer 2027 mit einem langen Betreff, der umbrechen muss', { tags }),
  brief('Beitragsanpassung', { from: 'Probe-Versicherung AG', category: 'Versicherung', tags: [tags[1]] }),
  brief('Zählerstand ablesen', { from: 'Stadtwerke Musterstadt', category: 'Energie', fileCount: 1 }),
  ...Array.from({ length: 8 }, (_, i) => brief(`Erfundener Brief ${i + 1}`, { category: i % 2 ? 'Bank' : 'Sonstiges', fileCount: 0 })),
];
const optionen = { source: 'all', unreadOnly: false, starredOnly: false, limit: 50, offset: 0 };
const feed = (liste: typeof items) => ({
  items: liste,
  contracts: [{ id: 1, name: 'Erfundener Stromvertrag', kind: 'Energie', monthly_amount: 64.5, end_date: null, notice_deadline: heute, days_until_notice: 12 }],
  accounts: [], categories: ['Bank', 'Behörde', 'Energie', 'Sonstiges', 'Versicherung'], failures: {},
  counts: { mail: 0, letters: liste.length, mailUnread: 0 }, hasMore: liste.length > 10, options: optionen,
  canSeeLetters: true, mailAktiv: false,
});
const offenerBrief = {
  id: 1, title: items[0].title, sender: 'Erfundene Behörde', category: 'Behörde', received_date: heute, created_at: heute,
  summary: items[0].preview, is_archived: false, file_count: 2, tags, snoozed_until: null, letter_date: heute,
  ocr_text: 'Sehr geehrte Probe,\n\nerfundener Brieftext über mehrere Zeilen.\n\nMit freundlichen Grüßen', notes: 'Bis 31. bezahlen.',
  files: [{ id: 1, filename: 'a.pdf', original_filename: 'scan-1.pdf', content_type: 'application/pdf', file_size: 120000, page_number: 1 },
    { id: 2, filename: 'b.jpg', original_filename: 'scan-2.jpg', content_type: 'image/jpeg', file_size: 80000, page_number: 2 }],
};
const user = { id: 'probe', email: 'probe@example.invalid', name: 'Probe' };
const q = new URLSearchParams(location.search).get('seite') ?? 'liste';
const daten = {
  feed: feed(q === 'leer' ? [] : items), offeneMail: null, offenerBrief: q === 'brief' ? offenerBrief : null,
  entwurf: null, ladeFehler: null,
};
mount(Probe, { target: document.getElementById('app')!, props: { Seite: Start, daten, layout: { user, host: 'post.home.arpa' } } });
