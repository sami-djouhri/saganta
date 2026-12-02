# Notizen: Sichtmodell „privat als Vorgabe“ (seit 2026-11-22)

Entscheide vom 22.11.: privat ist die Vorgabe, alles wird im Gerät
verschlüsselt (Titel, Text, Tags, Anhänge). Klartext gibt es nur in
ausdrücklich **gemeinsamen** Notizbüchern (das erste heißt „Homelab“). Es gilt
**eine Passphrase für Tagebuch und Notizen**, mit demselben Notfallzettel.

Drei Umsetzungen müssen dasselbe Format sprechen:

| Wo | Datei |
|---|---|
| Dienst (prüft Form, versiegelt Klartext) | `services/notizen-api/app/krypto.py`, `sicht.py`, `routes_tresor.py` |
| Web | `apps/notizen/src/lib/sicht/` |
| App (Android und Linux) | `saganta-apps/feature-notizen/.../sicht/` |

`vektoren.json` sind Prüfwerte (erzeugt mit `vektoren-erzeugen.mjs`, eine
eigene schlichte WebCrypto-Fassung). Jede Umsetzung hat einen Test, der sie
öffnet. Ändert sich das Format, gibt es eine neue Version `v`, die alte bleibt lesbar.

## Schlüssel

```
Passphrase ──PBKDF2-SHA256 (Salz, Iterationen aus dem Tagebuch)──► KEK
KEK ──AES-GCM entpacken (wrap_passphrase, wrap_passphrase_iv)──► Tagebuch-DEK (32 Byte)
   (oder Notfallzettel: normalisiert, salz_/wrap_wiederherstellung)
DEK ──AES-GCM entschlüsseln (nk_wrap, nk_iv)──► NK, der Notiz-Schlüssel (32 Byte roh)
NK  ──AES-GCM entschlüsseln (einwurf_priv, einwurf_priv_iv)──► PKCS#8 des Einwurf-Schlüssels (P-256)
```

- Die Tagebuch-Pakete liefert `GET /api/tresor` der notizen-api (`tagebuch`,
  `tagebuch_status`), die sie lesend beim tagebuch-api holt. Die Einträge des
  Tagebuchs fragt sie nie an. `tagebuch_status`: `ok`, `fehlt` (Tagebuch-Tresor
  noch nicht eingerichtet: erst im Tagebuch einrichten), `nicht_erreichbar`.
- `notizen` ist `null`, solange es keinen Notiz-Tresor gibt. Dann erzeugt das
  Gerät beim ersten Entsperren NK und das P-256-Paar und schickt
  `PUT /api/tresor` (`nk_wrap`, `nk_iv`, `einwurf_pub` = SPKI-DER,
  `einwurf_priv` = AES-GCM(NK, PKCS#8), `einwurf_priv_iv`). Der Dienst
  versiegelt dabei den ganzen Bestand außerhalb gemeinsamer Bücher in einem Zug
  (Notizen, frühere Stände, Papierkorb) und legt „Homelab“ als gemeinsames Buch
  an. Ein zweites PUT ist 409.
- Base64 überall mit Auffüllung (Standard-Alphabet). AES-GCM: 12 Byte IV,
  16 Byte Siegel am Ende, keine Zusatzdaten (AAD).

## Chiffrat einer Notiz (`chiffre`)

JSON-Text, eine Zeile:

```json
{"v":1,"art":"nk","iv":"<b64>","c":"<b64>"}
{"v":1,"art":"einwurf","epk":"<b64, 65 Byte>","iv":"<b64>","c":"<b64>"}
```

Klartext darin: `{"titel": "...", "inhalt": "...", "tags": ["..."]}` (UTF-8).

- `nk`: AES-256-GCM mit NK. So schreiben Web und App.
- `einwurf`: so versiegelt der Dienst, was im Klartext ankommt (Notiz dazu aus
  Kalender/Aufgaben/Projectdeck, ältere Clients, der Bestand beim Einrichten).
  `epk` ist der öffentliche Punkt eines Wegwerf-P-256-Schlüssels, unkomprimiert.
  Gemeinsames Geheimnis = ECDH(Einwurf-Privat, epk), 32 Byte (x-Koordinate).
  Schlüssel = HKDF-SHA256(ikm = Geheimnis, salt = epk,
  info = `saganta-notizen-einwurf-v1`, 32 Byte). Dann AES-256-GCM.
- Beim nächsten Speichern schreibt das Gerät `art: nk`; ein Umschlüsseln nur
  zum Lesen ist nicht nötig.

## Anhänge privater Notizen

Datei = IV (12 Byte) ‖ AES-GCM(NK, Datei). Hochladen als
`application/octet-stream` mit Formularfeld `meta_chiffre` = Chiffrat wie oben
mit Klartext `{"dateiname": "...", "mime": "..."}`. Der Dienst speichert
`dateiname = verschluesselt.bin` und liefert die Datei nur als Download.

## Was der Dienst durchsetzt (sobald ein Notiz-Tresor existiert)

- Klartext außerhalb eines gemeinsamen Buchs wird sofort versiegelt, nie gespeichert.
- Klartext auf eine private Notiz: 409 (ein alter Client schriebe sonst leere
  Felder zurück). Wieder offen nur mit `privat: false` in einem gemeinsamen Buch.
- Eine Notiz aus dem gemeinsamen Buch nehmen, das Buch auf privat stellen oder
  löschen: die Notizen darin werden versiegelt.
- Freigaben privater Notizen nur `chiffriert` mit `schluessel_quelle: passwort`.
- Anhänge privater Notizen nur mit `meta_chiffre`.

## Was das Gerät übernimmt

Suche, Tags, `[[Titel]]`-Verweise und Ausschnitte privater Notizen entstehen
nach dem Entschlüsseln im Gerät. Der Dienst liefert für private Notizen leere
Titel und `privat: true`; andere Apps zeigen dann „Private Notiz“.

## Entsperrt bleiben

- Web: NK und Einwurf-Privatschlüssel als **nicht auslesbare** CryptoKeys in
  IndexedDB, gemeinsam für alle Tabs, gesperrt nach 15 Minuten ohne Nutzung.
- App: einmal Passphrase, danach Fingerabdruck. NK liegt mit einem Schlüssel
  aus dem Android-Keystore verpackt (biometrisch gebunden), Sperre nach
  15 Minuten. Linux-Programm: Passphrase je Start.

## Grenzen, offen gesagt

- Alte restic-Sicherungen behalten den früheren Klartext bis zu ihrem Ablauf.
- Klartext, der über „Notiz dazu“ kommt, läuft einmal durch den Server
  (BFF der anderen App und notizen-api), gespeichert wird er nie.
- Ein manipulierter Rollout von Web oder App könnte die Passphrase abgreifen.
  Dagegen hilft erst die Diff-Freigabe (ZIELBILD 100 Stufe 2).
- Kein AAD: ein bösartiger Server könnte Chiffrate zweier Notizen vertauschen,
  lesen kann er sie nicht.
