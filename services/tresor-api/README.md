# tresor-api

Verwahrt die Wurzel der drei Ende-zu-Ende-Tresore (Tagebuch, Notizen, Kontakte):
den Datenschlüssel, verpackt einmal unter der Passphrase und einmal unter dem
Wiederherstellungsschlüssel. Der Dienst kann keinen davon öffnen; geöffnet wird
nur im Gerät.

Entstanden beim Stilllegen des Tagebuchs (Aufgabe 6850ba3b, Owner-Wahl 28.12.:
eigener Dienst statt shell-api oder auth-service). Tabelle und Routen sind
wortgleich aus `tagebuch-api` übernommen, damit die Abschrift Zeile für Zeile
prüfbar bleibt.

| Route | Zweck |
|---|---|
| `GET /api/tresor` | die verpackten Schlüssel des Mandanten, 404 = noch keiner |
| `PUT /api/tresor` | einmal einrichten, ein zweites Mal 409 |
| `POST /api/tresor/passphrase` | nur den Passphrase-Zweig neu verpacken |
| `/api/konto/*` | Auskunft und Löschung (`app/konto.py`) |

- **Netz:** allein `tresor-net` (`internal`), kein Weg nach draußen. Leser sind
  `kontakte-api` und `notizen-api` (`saganta_dienst.tresor_wurzel`, Zielgruppe
  `tresor-api`). Kein Browser, kein CORS, kein Vhost.
- **`.env`:** legt `infra/tresor-env-anlegen.sh` an (JWT_SECRET wie die beiden
  Leser, nie ausgegeben).
- **Umzug:** Befehls-Freigabe `saganta-tresor-umzug` startet den Dienst und
  schreibt die Zeilen aus `tagebuch-api` ab (`python -m app.abschrift`,
  vergleicht Anzahl und sha256 je Zeile, überschreibt nie). Bis dahin fragen
  die Leser den tagebuch-api als Rückweg.
- **Offen:** Passphrase ändern gab es nur in der Tagebuch-Oberfläche; ein Ersatz
  in der Shell fehlt noch (Aufgabe 6850ba3b, Schritt 4).

Tests: `bash scripts/ci-tests.sh tresor-api` (Quellbaum) oder `bash run-tests.sh`
(im Image).
