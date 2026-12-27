# Kontakte: Ende-zu-Ende verschlüsselt (seit 2026-11-22)

Entscheide vom 22.11.: Name, Telefon, Mail, Adresse, Wohnort, Geburts-
und Jahrestage, Gruppe und Notiz werden im Gerät verschlüsselt. Es gilt
**dieselbe Passphrase wie für Tagebuch und Notizen**, mit demselben
Notfallzettel. Vorbild und Grundlage ist `docs/notizen-sichtmodell/README.md`;
hier steht nur, was bei Kontakten anders ist.

| Wo | Datei |
|---|---|
| Dienst (prüft Form, versiegelt Klartext) | `services/kontakte-api/app/krypto.py`, `sicht.py`, `routes_tresor.py` |
| Web | `apps/kontakte/src/lib/sicht/` |
| App (Android und Linux) | `saganta-apps/feature-kontakte/.../sicht/` |

`vektoren.json` sind Prüfwerte (erzeugt mit `vektoren-erzeugen.mjs`). Jede
Umsetzung hat einen Test, der sie öffnet.

## Schlüssel

```
Passphrase ──PBKDF2──► KEK ──► Tagebuch-DEK          (wie bei Notizen)
DEK ──AES-GCM entschlüsseln (kk_wrap, kk_iv)──► KK, der Kontakt-Schlüssel (32 Byte)
KK  ──AES-GCM entschlüsseln (einwurf_priv, einwurf_priv_iv)──► PKCS#8 des Einwurf-Schlüssels (P-256)
```

- `GET /api/tresor` der kontakte-api liefert `tagebuch_status`, `tagebuch`
  (Pakete lesend vom tagebuch-api) und `kontakte` (`null` = noch kein Tresor).
- Beim ersten Entsperren erzeugt das Gerät KK und das P-256-Paar und schickt
  `PUT /api/tresor` (`kk_wrap`, `kk_iv`, `einwurf_pub`, `einwurf_priv`,
  `einwurf_priv_iv`). Der Dienst versiegelt dabei den ganzen Bestand samt
  Papierkorb in einer Transaktion, schreibt die Datei neu (VACUUM) und schickt
  dem Kalender den Spiegel ohne Namen. Ein zweites PUT ist 409.
- Das erste Entsperren sollte im Web passieren (wie bei Notizen: ob jeder
  Browser einen von Java erzeugten PKCS#8 importiert, ist ungeprüft).

## Chiffrat eines Kontakts (`chiffre`)

```json
{"v":1,"art":"kk","iv":"<b64>","c":"<b64>"}
{"v":1,"art":"einwurf","epk":"<b64, 65 Byte>","iv":"<b64>","c":"<b64>"}
```

Klartext darin (UTF-8-JSON, fehlende Felder gelten als leer):

```json
{"name": "...", "telefon": "...", "email": "...", "adresse": "...",
 "gruppe": "...", "notiz": "...", "geburtstag": "JJJJ-MM-TT",
 "jahrestage": [{"bezeichnung": "...", "datum": "JJJJ-MM-TT"}],
 "lat": 0.0, "lon": 0.0, "ort_genauigkeit": "adresse|strasse|ort|hand",
 "telefone": [{"art": "mobil|privat|arbeit|sonst", "wert": "..."}],
 "emails": [{"art": "privat|arbeit|sonst", "wert": "..."}],
 "adressen": [{"art": "wohnung|arbeit|sonst", "wert": "..."}],
 "links": [{"bezeichnung": "...", "url": "https://..."}],
 "beziehungen": [{"art": "Schwester", "kontakt_id": "<id>|null", "name": "..."}],
 "zusatz": "Arbeit|null"}
```

- Seit 2026-12-23 (Feldstand 3): `zusatz` unterscheidet Menschen mit gleichem
  Namen („Anna (Arbeit)“), höchstens 60 Zeichen. Es steht **nur im Chiffrat**;
  offene Kontakte haben keinen, der Dienst kennt das Feld nicht. Zwei
  verschiedene Zusätze nehmen ein Paar aus der Dubletten-Frage. Ins
  Geräte-Adressbuch geht nur der Name: der Abgleich läuft in beide Richtungen.

- Seit 2026-12-13 (Feldstand 2): die Listen tragen alle Nummern, Mails und
  Adressen; `telefon`/`email` sind ihr erster Eintrag, `adresse` die erste
  Wohnung (sonst die erste). Ein Kontakt ohne Listen zeigt sein Einzelfeld als
  einzigen Eintrag (Regel in `app/mehrfach.py`, `lib/mehrfach.ts`, `Mehrfach.kt`).
- **Unbekannte Felder bleiben erhalten.** Web und App lesen, was sie nicht
  kennen, in einen Rest und schreiben ihn beim Speichern wieder mit. Zusätzlich
  meldet jeder Schreibaufruf `felder_stand`; ein Chiffrat mit höherem Stand
  nimmt der Dienst von einem Client mit niedrigerem nicht an (409), weil der
  die neueren Felder beim Entschlüsseln verworfen hätte.
- **Profilbild** in eigener Spalte (`GET|PUT|DELETE /api/kontakte/{id}/bild`),
  damit die Liste es nicht mitschleppt: offen `{"bild": "<base64 JPEG/PNG>"}`,
  verschlüsselt `{"chiffre": ...}` mit dem Klartext `{"bild": "<base64>"}`.
  Mit Tresor versiegelt der Dienst ein offen ankommendes Bild sofort.
  `bild_stand` am Kontakt wechselt mit jedem Bild.

- `kk`: AES-256-GCM mit KK. So schreiben Web und App.
- `einwurf`: wie bei Notizen, HKDF-`info` = `saganta-kontakte-einwurf-v1`.
  So versiegelt der Dienst Klartext von älteren Clients und den Bestand.

## Was offen bleibt

| Feld | Warum |
|---|---|
| `termine` (Kennung, Titel, Beginn) | Der Titel steht im Kalender ohnehin im Klartext; der Kalender fragt `GET /api/verweise/termin/{ref}`, um „Kontakt (privat)“ zu zeigen |
| `spiegel` (`[{"art": "geburtstag"\|"jahrestag", "md": "MM-TT"}]`) | Daraus macht der Kalender „Geburtstag (privat)“ mit Platzhalterjahr 2000, ohne Alter und ohne ntfy. Das Gerät bildet ihn bei jedem Speichern |
| `herkunft`, `geloescht_am`, Zeitstempel, `felder_stand`, `bild_stand` | Verwaltung |

## Was der Dienst durchsetzt (sobald ein Tresor existiert)

- Klartext beim Anlegen wird sofort versiegelt (ohne Adresssuche).
- Klartext auf einen verschlüsselten Kontakt: 409 (ein alter Client schriebe
  sonst leere Felder zurück). `termine` allein darf weiter gesetzt werden.
- Ein Chiffrat ohne Tresor: 409.
- Chiffrat und Klartext in einem Aufruf: 422.

## Was das Gerät übernimmt

Suche, Gruppen, Sortierung, die nächsten 30 Tage, Dubletten und die
Geburtstagserinnerung mit Namen. Die Adresssuche fragt das Gerät über
`POST /api/orte/aufloesen` (nichts gespeichert, nichts protokolliert) und legt
den Punkt ins Chiffrat. Die Karte (karten.home.arpa) entsperrt selbst.

## Grenzen, offen gesagt

- Alte restic-Sicherungen behalten den früheren Klartext bis zu ihrem Ablauf.
- Eine Adresse läuft beim Auflösen einmal durch den Dienst, gespeichert wird sie nie.
- Ein manipulierter Rollout von Web oder App könnte die Passphrase abgreifen
  (Diff-Freigabe, ZIELBILD 100 Stufe 2).
- Im Android-Adressbuch (Konto „Saganta“, Entscheid) liegen die Kontakte
  entschlüsselt; dort kann jede App mit Kontaktrecht sie lesen.
