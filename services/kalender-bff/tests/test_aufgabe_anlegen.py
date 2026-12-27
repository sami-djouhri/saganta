"""Aufgaben aus dem Kalender landen im Aufgaben-Dienst (seit 2026-12-12).

Vorher gingen Schnellerfassung („als Aufgabe merken“) und „Aufgabe anlegen“
der App an die Todo-Tabelle des Kalenders, die seit dem Umzug niemand liest.
Der Aufgaben-Dienst wird nachgebaut: er prueft das Token wie das Original und
haelt Rumpf und Aufrufer fest. Der Kalender selbst darf nie gefragt werden.
"""
import json
import os
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

os.environ.setdefault("JWT_SECRET", "test-secret-nur-fuer-den-testlauf")
os.environ.setdefault("ALLOWED_SUBS", "owner-sub")
os.environ.setdefault("KALENDER_TENANT_SECRET", "test-tenant-geheimnis")

from fastapi.testclient import TestClient  # noqa: E402
from jose import jwt  # noqa: E402

ANGELEGT: list[tuple[str, dict]] = []  # (sub, Rumpf)
ANTWORT_CODE = [201]


class AufgabenNachbau(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):  # noqa: N802
        from app.config import settings
        kopf = self.headers.get("Authorization", "")
        try:
            nutzlast = jwt.decode(kopf.removeprefix("Bearer "), settings.jwt_secret,
                                  algorithms=["HS256"], audience="aufgaben-api")
        except Exception:
            self.send_response(401)
            self.end_headers()
            return
        if self.path != "/api/aufgaben":
            self.send_response(404)
            self.end_headers()
            return
        rumpf = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        ANGELEGT.append((nutzlast["sub"], rumpf))
        antwort = {"id": "neu-1", "titel": rumpf["titel"], "notiz": rumpf.get("notiz"),
                   "prioritaet": rumpf.get("prioritaet", "mittel"),
                   "faellig": rumpf.get("faellig"), "dauer_min": rumpf.get("dauer_min")}
        self.send_response(ANTWORT_CODE[0])
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(antwort).encode())


def _jwt(sub: str = "owner-sub") -> str:
    from app.config import settings
    return jwt.encode({"iss": "saganta", "sub": sub, "aud": "kalender-bff", "email": "t@example.invalid",
                       "iat": int(time.time()), "exp": int(time.time()) + 300},
                      settings.jwt_secret, algorithm=settings.jwt_algorithm)


def _kalender_verboten(*_a, **_k):
    raise AssertionError("Aufgabe ging an den Kalender statt an den Aufgaben-Dienst")


class AufgabeAnlegenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), AufgabenNachbau)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        from app.config import settings
        cls.alt = settings.aufgaben_api_url
        settings.aufgaben_api_url = f"http://127.0.0.1:{cls.server.server_port}"
        from app.main import app
        cls.klient = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        from app.config import settings
        settings.aufgaben_api_url = cls.alt
        cls.server.shutdown()

    def setUp(self):
        ANGELEGT.clear()
        ANTWORT_CODE[0] = 201
        self.kopf = {"Authorization": f"Bearer {_jwt()}"}
        # Beide alten Wege zum Kalender sperren: wer sie nimmt, faellt durch.
        self.sperren = [
            mock.patch("app.routes_capture.authed_kalender_client", _kalender_verboten),
            mock.patch("app.routes_tasks._upstream", _kalender_verboten),
        ]
        for s in self.sperren:
            s.start()

    def tearDown(self):
        for s in self.sperren:
            s.stop()

    def test_schnellerfassung_aufgabe_ohne_zeit(self):
        r = self.klient.post("/api/capture/commit", headers=self.kopf,
                             json={"type": "todo", "title": "Steuer abgeben", "date": "2026-12-14"})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json(), {"type": "todo", "id": "neu-1", "title": "Steuer abgeben",
                                    "due_date": "2026-12-14"})
        self.assertEqual(ANGELEGT, [("owner-sub", {"titel": "Steuer abgeben", "faellig": "2026-12-14"})])

    def test_schnellerfassung_gewaehlter_block(self):
        r = self.klient.post("/api/capture/commit", headers=self.kopf, json={
            "type": "todo", "title": "Keller", "date": "2026-12-14",
            "start_time": "10:00", "end_time": "12:00", "dauer_min": 120})
        self.assertEqual(r.status_code, 201, r.text)
        _, rumpf = ANGELEGT[0]
        self.assertEqual(rumpf["start"], "2026-12-14T10:00:00")
        self.assertEqual(rumpf["ende"], "2026-12-14T12:00:00")
        self.assertEqual(rumpf["tag"], "2026-12-14")
        self.assertEqual(rumpf["dauer_min"], 120)

    def test_app_anlegen_uebersetzt_felder_und_antwortet_in_todo_form(self):
        r = self.klient.post("/api/todos", headers=self.kopf, json={
            "title": "Arzt anrufen", "description": "wegen Befund", "priority": "dringend",
            "due_date": "2026-12-15", "due_time": "09:00", "estimated_minutes": 15,
            "energy_required": "low", "project_id": "kal-projekt-7"})
        self.assertEqual(r.status_code, 201, r.text)
        _, rumpf = ANGELEGT[0]
        self.assertEqual(rumpf, {
            "titel": "Arzt anrufen", "notiz": "wegen Befund", "prioritaet": "hoch",
            "energie": "niedrig", "faellig": "2026-12-15", "dauer_min": 15,
            "start": "2026-12-15T09:00:00", "tag": "2026-12-15", "ende": "2026-12-15T09:15:00"})
        aus = r.json()
        # Pflichtfelder von TodoPayload in der Kalender-App
        for feld in ("id", "title", "description", "priority", "due_date", "due_time",
                     "completed", "completed_at", "recurrence", "project_id"):
            self.assertIn(feld, aus)
        self.assertEqual(aus["id"], "neu-1")
        self.assertFalse(aus["completed"])

    def test_dienst_aus_heisst_503_statt_wortlos_verloren(self):
        ANTWORT_CODE[0] = 500
        r = self.klient.post("/api/todos", headers=self.kopf, json={"title": "x"})
        self.assertEqual(r.status_code, 503)

    def test_termin_bleibt_im_kalender(self):
        aufgerufen = []

        class Klient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                return False

            async def post(self, pfad, json):
                aufgerufen.append(pfad)

                class R:
                    status_code = 201
                    content = b"{}"

                    @staticmethod
                    def json():
                        return {"type": "event", "id": "e1"}
                return R()

        with mock.patch("app.routes_capture.authed_kalender_client", lambda: Klient()):
            r = self.klient.post("/api/capture/commit", headers=self.kopf,
                                 json={"type": "event", "title": "Zahnarzt", "date": "2026-12-14"})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(aufgerufen, ["/api/capture/commit"])
        self.assertEqual(ANGELEGT, [])


if __name__ == "__main__":
    unittest.main()
