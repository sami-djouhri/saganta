# KI-Chat: Aktionsvertrag (Stufe 2 gebaut)

Stand 2026-11-02, **gemessen**: Fassung 3 von `scripts/assistent-messen.py`
traf mit `homelab-smart` 8 von 8 Testsätzen, Median 19,7 s, langsamste 46 s.
Die Aufteilung unten ist das Ergebnis von drei Messungen (4/8, 4/8, 8/8). Entscheide und Begründung:
interne Notiz, Plan im ProjectDeck, Projekt
„saganta“, Aufgaben „KI-Chat Stufe 1 bis 4“.

## Grundsätze (Entscheide 02.11.)

1. **Der Dienst schreibt nie selbst.** Das Modell liefert Aktionen, der Dienst
   prüft und ergänzt sie und gibt **Vorschlagskarten** zurück. Angelegt,
   geändert oder gelöscht wird erst nach einem Tipp, und zwar über die Wege,
   die die App ohnehin benutzt (Repository, Warteschlange, Bestätigungsdialoge).
   Grund wie bei `routes_chat.py`: am Kalender hängt die Weckkette.
2. **Nur Modelle im Haus** (`ERLAUBTE_MODELLE`), das gründliche zuerst.
3. **Verlauf nur bis zum Schließen.** Die App schickt den Gesprächsverlauf bei
   jeder Nachricht mit, der Dienst speichert nichts.
4. **Je Wunsch eine Karte.** Mehrere Wünsche in einer Nachricht ergeben
   mehrere Aktionen.
5. **Unklares wird geraten, nicht erfragt.** Fehlen Tag oder Dauer, nimmt der
   Dienst die nächste passende freie Zeit mit einer üblichen Dauer und legt
   zwei Alternativen dazu.
6. **Kennungen nur aus dem Kontext.** Das Modell darf nur `id`s verwenden, die
   in der mitgeschickten Liste stehen. Eine unbekannte Kennung verwirft die
   Aktion, statt etwas Falsches zu treffen.

## Anfrage der App

```json
POST /api/assistent
{
  "verlauf": [{"rolle": "nutzer", "text": "..."}, {"rolle": "assistent", "text": "..."}],
  "nachricht": "plane morgen 2 Stunden Steuer ein und sag das Kino ab",
  "app": "kalender"
}
```

## Arbeitsteilung: das Modell versteht, Regeln rechnen

Das ist der Kern, und er ist gemessen. Das Modell rechnet keine Tage
(„Freitag“ wurde zum Mittwoch), erfindet freie Zeiten („Dienstag 00:00 bis
02:00“) und lässt unter einem erzwungenen Schema jedes optionale Feld weg.
Deshalb liefert es **nur, was ein Sprachmodell kann**:

| Feld (alle Pflicht, `null` erlaubt) | Inhalt |
|---|---|
| `art` | was getan werden soll (Liste unten) |
| `ausschnitt` | der Teil der Nachricht, der zu diesem Wunsch gehört, **wörtlich** |
| `titel` | Name eines neuen Termins oder einer Aufgabe |
| `ziel_id` | Kennung aus dem Kontext (`e-` Termin, `s-` Sitzung, `t-` Aufgabe) |
| `umfang` | bei Serien `dieser` / `ab_hier` / `alle` |
| `typ` | bei Tagestyp und Urlaub |

Tag, Uhrzeit und Dauer rechnet der Dienst aus `ausschnitt`, mit den Regeln
des Freitext-Parsers (`/api/capture` des Kalenders). Freie Zeit rechnet der
Planer (`block_vorschlaege`). Erzwungen wird das Format als `response_format`
mit JSON-Schema; die Fassung steht in `scripts/assistent-messen.py` (`SCHEMA`,
`SYSTEM` samt Beispielen) und wird für den Endpunkt übernommen.

```json
{
  "antwort": "Ein kurzer Satz an den Nutzer.",
  "aktionen": [
    {"art": "termin_anlegen", "ausschnitt": "morgen 2 Stunden Steuer", "titel": "Steuer", "ziel_id": null, "umfang": null, "typ": null},
    {"art": "termin_loeschen", "ausschnitt": "Training faellt nur diese Woche aus", "titel": null, "ziel_id": "e-3", "umfang": "dieser", "typ": null}
  ]
}
```

| `art` | was der Dienst daraus macht |
|---|---|
| `frage` | nur `antwort`; Zahlen zu freier Zeit kommen vom Planer, nicht vom Modell |
| `freie_zeit` | seit 2026-11-03: Zeitraum (heute, morgen, Tag, diese/nächste Woche, (nächstes) Wochenende, sonst 7 Tage) und Dauer nach Regeln, Zeiten aus `/api/schedule/free-slots` (8 bis 22 Uhr). Die Antwort ist die Rechnung, der Satz des Modells entfällt; keine Karte |
| `termin_anlegen` | Tag/Uhrzeit/Dauer aus dem Ausschnitt; ohne Uhrzeit bis zu 3 freie Zeiten |
| `termin_aendern` / `termin_loeschen` | `ziel_id` + `umfang`; neuer Tag/Uhrzeit aus dem Ausschnitt |
| `serie_anlegen` | Regel aus `RecurrencePreset` (noch nicht gemessen) |
| `aufgabe_anlegen` / `aufgabe_erledigt` / … | Fälligkeit aus dem Ausschnitt |
| `sitzung_verschieben` / `annehmen` / `absagen` | `ziel_id` (`s-`), neuer Tag aus dem Ausschnitt |
| `gewohnheit_wochenziel` | Stunden aus dem Ausschnitt (noch nicht gemessen) |
| `tagestyp_setzen` / `urlaub_bereich` | `typ`, Tag(e) aus dem Ausschnitt; steuert den Wecker, Karte trägt einen Hinweis |
| `tag_planen` | seit 2026-12-24, **ohne Modell**: Vorschau des Tagesplaners im Aufgaben-Dienst (`POST /api/planen`, `festlegen: false`); je Aufgabe eine Karte `aufgabe_einplanen` (`daten`: `aufgabe_id`, `start`, `ende`; ausgeführt über `POST /api/aufgaben/{id}/einplanen`), höchstens fünf. Wer `aufgabe_einplanen` nicht in `kann` nennt, bekommt dafür `termin_anlegen`-Karten |
| `ziel_anlegen` | Tag aus dem Ausschnitt (noch nicht gemessen) |
| `pause_aktion` | seit 2026-12-12, **ohne Modell**: „ich rauche gerade“ / „kurze Pause“ erkennt `routes_chat.absicht` vor dem Modell, der Kalender legt den Pausenblock an (`/api/zeit/pause`, verlängert oder verschiebt die betroffene Sitzung). Karten je Folgeknopf (`aktion`: `verlaengern`, `schieben` mit `sitzung_id`+`minuten`, `timer_anhalten`); die App führt sie über `POST /api/chat/aktion` aus, nicht über einen eigenen Schreibweg |

## Antwort an die App

```json
{
  "antwort": "Zwei Vorschläge.",
  "karten": [
    {"id": "k1", "art": "termin_anlegen", "text": "Steuer, morgen", "optionen": [
      {"text": "14:00 bis 16:00", "daten": {...}}, {"text": "16:30 bis 18:30", "daten": {...}}
    ], "hinweis": null},
    {"id": "k2", "art": "termin_loeschen", "text": "Kino mit Tim absagen (heute 19:00)", "optionen": [{"text": "Absagen", "daten": {...}}]}
  ],
  "verworfen": [{"grund": "unbekannte Kennung e-999"}],
  "modell": "homelab-smart"
}
```

`daten` ist das, was die App an ihren vorhandenen Schreibweg übergibt
(`EventUpsertRequest`, `TodoUpsertRequest`, Sitzungsschritt, Tagestyp). Damit
greifen Warteschlange, Konfliktprüfung und Nachplanen wie bei jeder Eingabe von
Hand.

## Messstand und Folgen für Stufe 2

- **Modell:** `homelab-smart` (LXC 201). `homelab-fast` scheidet aus (1/8,
  Median 81 s, legte für „sag das Kino ab“ einen Termin an). Welches Modell genau
  hinter dem Alias läuft, ist für den Vertrag zweitrangig; die Messung gilt für
  den Alias.
- **Key:** `saganta-kalender-bff` seit 2026-11-02, Abgleich `ok`, ohne
  `homelab-large` (gamehost). Vorher hatte der Dienst gar keinen, `POST /api/chat`
  antwortete immer 503.
- **Zeit:** Median 20 s, bis 46 s. `llm_timeout_seconds` (30 s) muss für den
  Assistenten auf 90 s, und der Chat braucht eine Warteanzeige.
- **Noch nicht gemessen:** Serien anlegen, Wochenziel, Tagesziel, Urlaub über
  einen Zeitraum, Rückbezug im Verlauf („lieber 15 Uhr“). Vor Stufe 2 die
  Testsätze ergänzen.

## Stufe 2 gebaut (2026-11-03)

`POST /api/assistent` in `app/routes_assistent.py`, App 0.8.8 (Sprechblase im
Kopf, Blatt von unten, Karten). Kontext mit Kurzkennungen (`e-3`, `s-1`,
`t-1`), Zuordnung nur im Dienst; Tagestyp-Ereignisse stehen nicht im Kontext.
Arten zusätzlich: `ziel_anlegen`. Noch ohne Karte: `tag_planen`, Serien
anlegen, Wochenziel (werden als „nicht übernommen“ gemeldet).

Gemessen mit `homelab-smart`: 15 von 15 Sätzen richtig, darunter Rückbezug
(„lieber 15 Uhr“), Urlaub über einen Zeitraum, Tagesziel, „ab jetzt immer“ =
`ab_hier`. Antwortzeit 12 bis 57 s. Deshalb drei Wartezeiten: App 100 s,
`assistent_timeout_seconds` 90 s, Tardis `location = /api/assistent` 120 s
(Vorgabe 60 s hätte die langsamsten Antworten abgeschnitten).

⚠️ Eine reine Frage beantwortet das Modell selbst; Zahlen zu freier Zeit
kommen dabei noch nicht vom Planer. Offen für Stufe 3.

## Tempo (gemessen 2026-11-04)

Der Wirt (gpt-oss-20b auf LXC 201, CPU) liest rund **15 Token/s** ein. Bis zum
03.11. wurde fast jede Anfrage komplett neu eingelesen (~1830 Token, rund
2 min), BFF (90 s), Tardis (120 s) und App (100 s) gaben vorher auf. Drei
Stellschrauben, alle nötig:

- `--swa-full` am llama-server (`docker/ai-llm-node17`): erst damit wird der
  Systemtext (877 Token) wiederverwendet.
- Kontext knapp und nach Tagen gruppiert, 14 statt 21 Tage (`KONTEXT_TAGE`).
- „jetzt HH:MM" steht am **Ende** des Kontexts; vorn hätte er jede Minute den
  ganzen Rest für den Cache neu gemacht (Test `test_kontext_aendert_sich_mit_der_uhrzeit_nur_in_der_letzten_zeile`).

Ergebnis: erste Frage 44 s, weitere 19 bis 27 s (vorher in der Regel Abbruch).
⚠️ Der Wirt hat **einen** Slot und wird mit marktdienst geteilt; läuft dort
gerade etwas, wartet der Chat dahinter.


## Feste Regeln vor dem Modell (2026-12-22)

`app/assistent_regeln.py`. Die Nachricht wird an „und", „;" (und im ersten
Versuch an Kommas) geteilt; erkennen feste Regeln **jeden** Teil, antwortet
der Dienst ohne Modell (`modell: null`), in Millisekunden. Erkannt werden:
Aufgabe anlegen („Aufgabe", „to do", „merk dir", „erinner mich", „ich muss
noch"), Aufgabe abhaken (Titelabgleich tolerant gegen Kürzung und Tippfehler,
nur bei eindeutigem Treffer), Urlaub/krank „vom … bis …" und „nächste Woche"
(Montag bis Sonntag), krank/frei an einem Tag, Absagen und Verschieben eines
bekannten Termins mit Serienumfang, Verschieben einer bekannten Sitzung, neuer
Termin mit Tag und Uhrzeit. Bleibt ein Teil offen, sieht das Modell die ganze
Nachricht, und `nachschaerfen` korrigiert danach Serienumfang, „statt" (Absage
plus Neuanlage wird Verschieben), Aufgabe statt Termin und Zeitraum statt Tag.

Das Messskript (`scripts/assistent-messen.py --eval-stdin`) geht seither
denselben Weg. Bis dahin mass es das Modell mit einer eigenen, älteren Fassung
von SYSTEM und ARTEN; die Grundlinie vom 13.12. (54,7 %) beschrieb also nicht
den Chat. Trockenprobe der Regeln allein: 81 der 128 Fälle richtig, 0 falsch,
47 gehen ans Modell. ⚠️ Die Regeln sind mit Blick auf den ganzen Katalog
entstanden, auch auf die zurückgehaltenen Fälle; deren Wert ist für diese
Fassung kein unabhängiger Beleg mehr. Neue Sätze in den Katalog, bevor man
daraus etwas schließt.

Zeit: der Assistent wartet seit 22.12. bis 180 s auf das Modell. Das Web fragt
als Auftrag nach (`apps/kalender/src/lib/server/auftraege.ts`), die App wartet
weiter 100 s.

## Echte Aufgaben, Tag planen, weitere Regeln (2026-12-24)

**Der Chat las seine offenen Aufgaben aus der Todo-Tabelle des Kalenders,
und die ist seit dem Umzug in den Aufgaben-Dienst (03.11.) leer.** „Steuer ist
erledigt“ fand im Betrieb nie eine Aufgabe, und die Eval merkte es nicht: sie
rechnet mit dem erfundenen Kontext aus `scripts/assistent-messen.py`. Seither:

- Kontext aus `GET /api/aufgaben` des Aufgaben-Dienstes (`routes_aufgaben.
  aufgaben_fuer_chat`): eigene Aufgaben alle, Projektaufgaben nur geheftet oder
  bis in 14 Tagen fällig, dringendste zuerst. Bis 150 stehen in der Zuordnung
  (für den Namensabgleich der Regeln), das Modell liest davon 15
  (`KONTEXT_AUFGABEN`, jede Zeile kostet auf dem CPU-Wirt rund eine Sekunde).
  Antwortet der Dienst nicht, arbeitet der Chat ohne Aufgaben weiter.
- `POST /api/todos/{id}/complete` und `/uncomplete` gehen zuerst an den
  Aufgaben-Dienst (`/erledigt`, `/offen`); nur bei 404 dort an den Kalender.
- `kann` in der Anfrage: Kartenarten, die der Aufrufer über den Grundbestand
  hinaus ausführt. Das Web schickt `aufgabe_einplanen`, die App noch nicht.

Neue feste Regeln: Tag planen („plane mir den Freitag“, auch als Frage mit
Aufforderung; nur wenn außer dem Tag nichts Eigenes im Satz steht), Termin mit
Tag und Dauer ohne Uhrzeit, „lieber/später/früher“ an einem bekannten Termin,
„frei“ als Frage statt als Tagestyp. `nachschaerfen` macht aus Abhaken nie eine
Absage; `kennung_pruefen` verwirft Kennungen, die fehlen oder nicht zur Art
passen, im Dienst wie im Messskript.

Nachspiel des Laufs vom 22.12. mit diesen Regeln (aufgezeichnete Modellantworten,
kein neuer Lauf): 127 von 128, 95 davon ohne Modell. ⚠️ Wie am 22.12. gilt:
die Regeln entstanden mit Blick auf den Katalog. Offen bleibt `falle-003`
(„Meeting mit Herrn Berg“ trifft „Besprechung“): die Karte nennt den Termin,
ein Tipp auf Verwerfen genügt.

## Frage ändert nichts, fremder Name wird Rückfrage (2026-12-27)

Der echte Lauf vom 25.12. stand bei 126 von 128. Beide Fehler hatten dieselbe
Form: eine Änderung, die der Satz nicht verlangt. Zwei Regeln am Ende von
`nachschaerfen`, nach allen Korrekturen (sonst würde aus der falschen Absage bei
„hak den Müll ab“ eine Rückfrage statt nichts):

- **Eine reine Frage ändert nichts** (`_ist_reine_frage`): Fragezeichen am Ende
  oder Fragewort vorn, und kein Zeichen einer Änderung, weder Auftrag
  („kannst du“, „bitte“, trag/leg/verschieb/sag ab …) noch Absage, Abhaken,
  Aufgabe oder „lieber/später/früher“. Dann bleiben nur `frage` und
  `freie_zeit`. Anlass `frage-009`: „was mache ich heute Abend?“ wurde richtig
  beantwortet und legte dazu das Kino ein zweites Mal an. „den Chor gibt es
  nicht mehr, oder was meinst du?“ endet mit Fragezeichen und ist eine Absage;
  deshalb zählen die Absage-Muster als Auftrag.
- **Ein Ziel, dessen Name im Satz nicht vorkommt** (`_nennt_anderes`): nennt
  der Satz etwas (Wörter außer Füllwörtern, Verben des Änderns und Zeit), und
  passt keines davon zum Namen des Ziels, wird `termin_aendern`/`termin_loeschen`
  zur Rückfrage. Gelesen werden Nachricht und Ausschnitt, damit „lieber 15 Uhr“
  mit Ausschnitt „morgen 15 Uhr Zahnarzt“ seinen Namen behält. Anlass
  `falle-003`: „Meeting mit Herrn Berg“ wurde „Besprechung Projekt Nordlicht“.
  Ein Synonym („Meeting“ für „Besprechung“) kostet damit eine Rückfrage statt
  eines falschen Vorschlags.
- Die Rückfrage trägt `rueckfrage`; der Dienst ersetzt damit den Satz des
  Modells („Ich verschiebe …“), Rechnungen zu freier Zeit und Plan bleiben
  dahinter stehen.

Geprüft gegen den Katalog: keine der 37 erwarteten Änderungen oder Absagen und
kein Fall mit erwarteter Aktion fällt unter eine der Regeln. Nachspiel des
Laufs vom 25.12. (aufgezeichnete Antworten): 128 von 128, anders als vorher nur
die beiden Anlassfälle. Ein echter Lauf steht aus (Freigabe `kalender-ki-eval`).
