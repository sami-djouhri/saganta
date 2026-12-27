import { describe, expect, it } from 'vitest';
import { anwesenheitRumpf } from './anwesenheit';

describe('anwesenheitRumpf', () => {
  it('nimmt die Ankunft nur bei frueher_schluss mit', () => {
    expect(anwesenheitRumpf('frueher_schluss', 'feierabend', '2026-12-07T12:00')).toEqual({
      art: 'frueher_schluss',
      antwort: 'feierabend',
      ankunft: '2026-12-07T12:00',
    });
    expect(anwesenheitRumpf('was_ist_heute', 'krank', '2026-12-07T12:00')).toEqual({ art: 'was_ist_heute', antwort: 'krank' });
  });

  it('lehnt Unsinn ab, bevor er den Dienst erreicht', () => {
    expect(anwesenheitRumpf('frueher_schluss', 'feierabend', '')).toBeNull();
    expect(anwesenheitRumpf('was_ist_heute', 'vielleicht', '')).toBeNull();
    expect(anwesenheitRumpf('quatsch', 'krank', '')).toBeNull();
  });
});
