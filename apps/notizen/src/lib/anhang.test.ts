import { describe, expect, it } from 'vitest';
import { anhangLoeschenFrage, groesseText } from './anhang';

describe('groesseText', () => {
  it('nennt Bytes, KB und MB', () => {
    expect(groesseText(512)).toBe('512 B');
    expect(groesseText(742_400)).toBe('725 KB');
    expect(groesseText(3 * 1024 * 1024)).toBe('3.0 MB');
  });
});

describe('anhangLoeschenFrage', () => {
  it('nennt Datei und Größe und sagt, dass es keinen Papierkorb gibt', () => {
    expect(anhangLoeschenFrage('typenschild.jpg', 742_400)).toBe(
      'Anhang löschen?\n\n„typenschild.jpg“ (725 KB) wird endgültig gelöscht. ' +
        'Anhänge kommen nicht in den Papierkorb.',
    );
  });
});
