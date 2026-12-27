import { describe, expect, it } from 'vitest';
import { rumpf } from './gewohnheiten';

function formular(mehr: Record<string, string> = {}): FormData {
  const fd = new FormData();
  const felder: Record<string, string> = {
    name: 'Lesen', color: '#4a9eff', category: 'lesen',
    target_hours_per_week: '3', session_duration_minutes: '30',
    weekday_start: '17:00', weekday_end: '20:00', weekend_start: '10:00', weekend_end: '18:00',
    wunschzeit: '', ...mehr,
  };
  for (const [k, v] of Object.entries(felder)) fd.set(k, v);
  return fd;
}

describe('Gewohnheit: Anstrengung', () => {
  it('schickt leer als automatisch immer mit', () => {
    const r = rumpf(formular());
    expect('daten' in r && r.daten.anstrengung).toBe('');
  });

  it('nimmt die drei Stufen und lehnt anderes ab', () => {
    const r = rumpf(formular({ anstrengung: 'leicht' }));
    expect('daten' in r && r.daten.anstrengung).toBe('leicht');
    expect(rumpf(formular({ anstrengung: '7' }))).toEqual({ fehler: 'Unbekannte Anstrengung.' });
  });
});
