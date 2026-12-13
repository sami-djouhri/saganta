import { describe, expect, it } from 'vitest';
import { einzelfelder, gegenrichtung, linksAus, listenVon, sichereUrl } from './mehrfach';
import { kontaktAus } from './formular';
import { alsFormular, finden, zusammen, type DublettenKontakt } from './dubletten';
import { lesen, schreiben } from './vcard';

const leer: DublettenKontakt = {
  id: 'x', name: '', telefon: null, email: null, adresse: null, geburtstag: null, gruppe: null, notiz: null,
  jahrestage: [], termine: [],
};

describe('mehrfach', () => {
  it('Einzelfeld ist der erste Eintrag, bei Adressen die Wohnung (wie mehrfach.py)', () => {
    expect(
      einzelfelder({
        telefone: [{ art: 'arbeit', wert: '030' }, { art: 'mobil', wert: '0151' }],
        emails: [],
        adressen: [{ art: 'arbeit', wert: 'Büro' }, { art: 'wohnung', wert: 'Heim' }],
      }),
    ).toEqual({ telefon: '030', email: null, adresse: 'Heim' });
  });

  it('Altbestand mit nur dem Einzelfeld ergibt einen Eintrag', () => {
    const l = listenVon({ telefon: '0170', email: null, adresse: 'Weg 3' });
    expect(l.telefone).toEqual([{ art: 'sonst', wert: '0170' }]);
    expect(l.adressen).toEqual([{ art: 'wohnung', wert: 'Weg 3' }]);
  });

  it('nur http(s) als Webseite, ein nacktes example.org wird https', () => {
    expect(sichereUrl('javascript:alert(1)')).toBeNull();
    expect(sichereUrl('data:text/html,x')).toBeNull();
    expect(sichereUrl('example.org/a')).toBe('https://example.org/a');
    expect(linksAus([{ url: 'JavaScript:x' }, { url: 'http://a.example' }])).toEqual([{ bezeichnung: '', url: 'http://a.example' }]);
  });

  it('Gegenrichtung: wer auf mich zeigt', () => {
    const z = gegenrichtung('a', [
      { id: 'b', name: 'Bert', beziehungen: [{ art: 'Schwester', kontakt_id: 'a', name: 'Anna' }] },
      { id: 'c', name: 'Cem', gesperrt: true, beziehungen: [{ art: 'Chefin', kontakt_id: 'a', name: '' }] },
    ]);
    expect(z).toEqual([{ von: 'b', name: 'Bert', art: 'Schwester' }]);
  });

  it('Formular mit Listenzeilen', () => {
    const fd = new FormData();
    fd.set('name', 'Anna');
    for (const [a, w] of [['mobil', '0151'], ['arbeit', ' '], ['privat', '030']]) {
      fd.append('tel_art', a!);
      fd.append('tel_wert', w!);
    }
    fd.append('bez_art', 'Bruder');
    fd.append('bez_kontakt', '');
    fd.append('bez_name', 'Bert');
    const k = kontaktAus(fd);
    expect(k.telefone).toEqual([{ art: 'mobil', wert: '0151' }, { art: 'privat', wert: '030' }]);
    expect(k.telefon).toBe('0151');
    expect(k.beziehungen).toEqual([{ art: 'Bruder', kontakt_id: null, name: 'Bert' }]);
  });
});

describe('Dubletten und vCard mit Listen', () => {
  it('eine zweite Nummer reicht für ein Paar; Zusammenführen vereinigt die Listen', () => {
    const a = { ...leer, id: 'a', name: 'Anna', telefone: [{ art: 'mobil', wert: '0151 111111' }] };
    const b = { ...leer, id: 'b', name: 'A. B.', telefone: [{ art: 'arbeit', wert: '030 222222' }, { art: 'mobil', wert: '+49 151 111111' }] };
    expect(finden([a, b])[0]?.grund).toBe('gleiche Nummer');
    const { entwurf } = zusammen(a, b);
    expect(entwurf.telefone!.map((t) => t.wert)).toEqual(['0151 111111', '030 222222']);
    expect(entwurf.telefon).toBe('0151 111111');
    expect(kontaktAus(alsFormular(entwurf)).telefone).toEqual(entwurf.telefone);
  });

  it('vCard: alle Nummern mit Typ, URL und Beziehung hin und zurück', () => {
    const k = {
      ...leer, name: 'Eva Muster',
      telefone: [{ art: 'mobil', wert: '0151' }, { art: 'arbeit', wert: '030' }],
      emails: [{ art: 'arbeit', wert: 'eva@example.invalid' }],
      adressen: [{ art: 'arbeit', wert: 'Büro 1' }, { art: 'wohnung', wert: 'Weg 2' }],
      links: [{ bezeichnung: 'Blog', url: 'https://example.invalid/eva' }],
      beziehungen: [{ art: 'Schwester', kontakt_id: 'z', name: 'Zoe' }],
    };
    const text = schreiben([k]);
    expect(text).toContain('TEL;TYPE=WORK:030');
    const [neu] = lesen(text + 'BEGIN:VCARD\r\nFN:Javi\r\nURL:javascript:x\r\nEND:VCARD\r\n');
    expect(neu!.telefone).toEqual(k.telefone);
    expect(neu!.adressen).toEqual(k.adressen);
    expect(neu!.adresse).toBe('Weg 2');
    expect(neu!.links).toEqual([{ bezeichnung: '', url: 'https://example.invalid/eva' }]);
    expect(neu!.beziehungen).toEqual([{ art: 'Schwester', kontakt_id: null, name: 'Zoe' }]);
    expect(lesen(text + 'BEGIN:VCARD\r\nFN:Javi\r\nURL:javascript:x\r\nEND:VCARD\r\n')[1]!.links).toEqual([]);
  });
});

describe('Profilbild', () => {
  it('verkleinert auf 256 px Kante, nie größer', async () => {
    const { zielmass } = await import('./bild');
    expect(zielmass(1024, 768)).toEqual({ b: 256, h: 192 });
    expect(zielmass(100, 300)).toEqual({ b: 85, h: 256 });
    expect(zielmass(120, 80)).toEqual({ b: 120, h: 80 });
  });
});
