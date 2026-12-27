"""Nachbardienste als Attrappe, fuer die Bilder auf saganta.de.

Ein Dienst, der fuer ein Bild als Einwegkopie laeuft, fragt seine Nachbarn
(Lager, MealPrep, Finanzen ...). Die echten duerfen es nicht sein: deren
Antworten waeren echte Daten. Diese Attrappe beantwortet die Fragen mit
erfundenen Werten aus einer JSON-Datei.

    python attrappe.py <antworten.json>

Aufbau der Datei: je Port ein Verzeichnis "METHODE /pfad" -> Antwort. Die
Abfrage (?...) zaehlt nicht. Eine Antwort ist entweder der Rumpf selbst oder
{"status": 404, "rumpf": ...}, wenn der Status nicht 200 sein soll.

    {"9101": {"GET /api/products": {"items": [], "total": 0}}}

Laeuft im Netz-Namensraum der Einwegkopie (docker --network container:...),
also nur auf deren localhost. Unbekannte Pfade bekommen 404, damit ein
fehlender Eintrag im Bild als Hinweis auffaellt statt als stiller Leerlauf.
"""

from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def handler_fuer(antworten: dict) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def _antworten(self) -> None:
            laenge = int(self.headers.get("Content-Length") or 0)
            if laenge:
                self.rfile.read(laenge)
            schluessel = f"{self.command} {self.path.split('?', 1)[0]}"
            eintrag = antworten.get(schluessel)
            status, rumpf = 200, eintrag
            if eintrag is None:
                status, rumpf = 404, {"detail": f"Attrappe kennt {schluessel} nicht"}
            elif isinstance(eintrag, dict) and set(eintrag) == {"status", "rumpf"}:
                status, rumpf = eintrag["status"], eintrag["rumpf"]
            daten = json.dumps(rumpf).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(daten)))
            self.end_headers()
            self.wfile.write(daten)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _antworten

        def log_message(self, fmt, *args):  # Zeile je Anfrage, damit Luecken sichtbar sind
            sys.stderr.write(f"attrappe {self.server.server_port}: {fmt % args}\n")

    return Handler


def main() -> None:
    with open(sys.argv[1], encoding="utf-8") as f:
        je_port = json.load(f)
    server = [ThreadingHTTPServer(("127.0.0.1", int(port)), handler_fuer(antworten))
              for port, antworten in je_port.items()]
    for s in server[1:]:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    server[0].serve_forever()


if __name__ == "__main__":
    main()
