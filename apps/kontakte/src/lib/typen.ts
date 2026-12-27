/** So liefert `kontakte-api` einen Kontakt. Browser und Server lesen diese Datei. */
import type { AdressArt, Beziehung, Eintrag, MailArt, TelefonArt, Verweis } from './mehrfach';

export interface Jahrestag {
  bezeichnung: string;
  datum: string;
}

export interface TerminVerweis {
  ref: string;
  label: string;
  start: string | null;
}

export interface Kontakt {
  id: string;
  name: string;
  telefon: string | null;
  email: string | null;
  adresse: string | null;
  geburtstag: string | null;
  jahrestage: Jahrestag[];
  gruppe: string | null;
  termine: TerminVerweis[];
  notiz: string | null;
  herkunft: string | null;
  lat: number | null;
  lon: number | null;
  /** `null` = noch nicht gesucht, `gefunden`, `nicht_gefunden`, `hand`. */
  ort_stand: string | null;
  /** `adresse` (Hausnummer), `strasse`, `ort` oder `hand`. */
  ort_genauigkeit: string | null;
  chiffre: string | null;
  /** Was der Kalender bekommt: Monat und Tag, ohne Jahr und Namen. */
  spiegel: { art: 'geburtstag' | 'jahrestag'; md: string }[];
  privat: boolean;
  telefone: Eintrag<TelefonArt>[];
  emails: Eintrag<MailArt>[];
  adressen: Eintrag<AdressArt>[];
  links: Verweis[];
  beziehungen: Beziehung[];
  felder_stand: number;
  /** Nur bei verschlüsselten Kontakten, aus dem Chiffrat (der Dienst liefert das Feld nie). */
  zusatz?: string | null;
  /** Kennung des Profilbilds, `null` = keins. */
  bild_stand: string | null;
  geloescht_am: string | null;
  erstellt_am: string;
  geaendert_am: string;
}

/** Ein Kontakt als Punkt auf der Karte (`GET /api/orte`). */
export interface Ort {
  id: string;
  name: string;
  adresse: string | null;
  gruppe: string | null;
  lat: number;
  lon: number;
  ort_genauigkeit: string | null;
}

export interface Orte {
  orte: Ort[];
  /** Verschluesselte Kontakte; ob und wo sie wohnen, sieht erst der Browser. */
  verschluesselt: { id: string; chiffre: string }[];
  nicht_gefunden: number;
  offen: number;
}

export interface Anstehend {
  kontakt_id: string;
  name: string;
  art: 'geburtstag' | 'jahrestag';
  bezeichnung: string;
  datum: string;
  in_tagen: number;
  zahl: number;
}

export interface Fundtermin {
  ref: string;
  label: string;
  start: string | null;
}
