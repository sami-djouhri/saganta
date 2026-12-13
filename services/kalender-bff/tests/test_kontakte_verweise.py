"""Kontakte am Termin: der Lese-Weg zur kontakte-api (seit 2026-12-13).

Die kontakte-api wird nachgebaut: sie prueft das Token wie das Original
(Zielgruppe, Signatur) und haelt fest, in wessen Namen gefragt wurde.
"""
import json
import os
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

os.environ.setdefault("JWT_SECRET", "test-secret-nur-fuer-den-testlauf")
os.environ.setdefault("ALLOWED_SUBS", "owner-sub")
os.environ.setdefault("KALENDER_TENANT_SECRET", "test-tenant-geheimnis")

from fastapi.testclient import TestClient  # noqa: E402
from jose import jwt  # noqa: E402

GEFRAGT: list[str] = []  # sub
ANTWORT = [200, {}]


class KontakteNachbau(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):  # noqa: N802
        from app.config import settings
        kopf = self.headers.get("Authorization", "")
        try:
            nutzlast = jwt.decode(kopf.removeprefix("Bearer "), settings.jwt_secret,
                                  algorithms=["HS256"], audience="kontakte-api")
        except Exception:
            self.send_response(401)
            self.end_headers()
            return
        if self.path != "/api/verweise/termine":
            self.send_response(404)
            self.end_headers()
            return
        GEFRAGT.append(nutzlast["sub"])
        self.send_response(ANTWORT[0])
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(ANTWORT[1]).encode())


def _jwt(sub: str = "owner-sub") -> str:
    from app.config import settings
    return jwt.encode({"iss": "saganta", "sub": sub, "aud": "kalender-bff", "email": "t@example.invalid",
                       "iat": int(time.time()), "exp": int(time.time()) + 300},
                      settings.jwt_secret, algorithm=settings.jwt_algorithm)


class KontakteVerweiseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), KontakteNachbau)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        from app.config import settings
        cls.alt = settings.kontakte_api_url
        settings.kontakte_api_url = f"http://127.0.0.1:{cls.server.server_port}"
        from app.main import app
        cls.klient = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        from app.config import settings
        settings.kontakte_api_url = cls.alt
        cls.server.shutdown()

    def setUp(self):
        GEFRAGT.clear()
        ANTWORT[0], ANTWORT[1] = 200, {}

    def _hole(self):
        return self.klient.get("/api/kontakte/verweise/termine",
                               headers={"Authorization": f"Bearer {_jwt()}"})

    def test_fragt_im_namen_des_aufrufers_und_reicht_durch(self):
        ANTWORT[1] = {"e1::2026-12-14": [{"id": "k1", "privat": False, "name": "Erika Musterfrau"}]}
        r = self._hole()
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json(), ANTWORT[1])
        self.assertEqual(GEFRAGT, ["owner-sub"])

    def test_privater_kontakt_kommt_ohne_namen_und_kaputte_eintraege_fallen(self):
        ANTWORT[1] = {
            "e1::2026-12-14": [{"id": "k2", "privat": True, "name": "darf nicht durch"},
                               {"id": 5, "privat": False, "name": "falsche Kennung"}],
            "e2::2026-12-15": [{"name": "ohne alles"}],
        }
        r = self._hole()
        self.assertEqual(r.json(), {"e1::2026-12-14": [{"id": "k2", "privat": True, "name": ""}]})

    def test_ohne_anmeldung_kein_aufruf(self):
        r = self.klient.get("/api/kontakte/verweise/termine")
        self.assertIn(r.status_code, (401, 403))
        self.assertEqual(GEFRAGT, [])

    def test_dienst_kaputt_ist_503(self):
        ANTWORT[0] = 500
        self.assertEqual(self._hole().status_code, 503)

    def test_dienst_weg_ist_503(self):
        from app.config import settings
        alt = settings.kontakte_api_url
        settings.kontakte_api_url = "http://127.0.0.1:1"
        try:
            self.assertEqual(self._hole().status_code, 503)
        finally:
            settings.kontakte_api_url = alt


if __name__ == "__main__":
    unittest.main()
