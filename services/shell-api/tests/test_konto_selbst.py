"""Koerperdaten und Loeschantrag: Mandant nur aus dem Token, Owner gesperrt."""

import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from jose import jwt
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import db as db_modul
from app import loeschantraege, models  # noqa: F401
from app.auth import EXPECTED_AUDIENCE
from app.config import settings
from app.main import app

OWNER = "owner-sub-1"


def _kopf(sub: str) -> dict:
    tok = jwt.encode(
        {"sub": sub, "iss": "saganta", "aud": EXPECTED_AUDIENCE, "email": f"{sub}@example.invalid",
         "exp": int(time.time()) + 60},
        settings.jwt_secret, algorithm=settings.jwt_algorithm,
    )
    return {"Authorization": f"Bearer {tok}"}


class KontoSelbstTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        engine = create_engine(f"sqlite:///{os.path.join(self.tmp, 't.db')}", future=True)
        db_modul.Base.metadata.create_all(engine)
        self.Session = sessionmaker(bind=engine, expire_on_commit=False)

        def _db():
            s = self.Session()
            try:
                yield s
            finally:
                s.close()

        app.dependency_overrides[db_modul.get_db] = _db
        self._owner, self._subs = settings.owner_sub, settings.allowed_subs
        settings.owner_sub, settings.allowed_subs = OWNER, []
        self.c = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        settings.owner_sub, settings.allowed_subs = self._owner, self._subs

    # Koerper
    def test_leer_ohne_zeile(self):
        r = self.c.get("/api/me/koerper", headers=_kopf("a"))
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()["gewicht_kg"])

    def test_patch_setzt_nur_mitgeschickte_felder(self):
        self.c.patch("/api/me/koerper", headers=_kopf("a"),
                     json={"geburtsdatum": "1990-05-01", "groesse_cm": 180, "geschlecht": "m"})
        r = self.c.patch("/api/me/koerper", headers=_kopf("a"), json={"gewicht_kg": 81.5})
        j = r.json()
        self.assertEqual(j["geburtsdatum"], "1990-05-01")
        self.assertEqual(j["groesse_cm"], 180)
        self.assertEqual(j["gewicht_kg"], 81.5)

    def test_mandanten_getrennt(self):
        self.c.patch("/api/me/koerper", headers=_kopf("a"), json={"gewicht_kg": 70})
        self.assertIsNone(self.c.get("/api/me/koerper", headers=_kopf("b")).json()["gewicht_kg"])

    def test_bedingtes_patch_mit_etag(self):
        """If-Match mit dem Stand aus dem GET: passt er nicht mehr, hat jemand
        dazwischen geschrieben, und der aeltere Schreiber bekommt 412 statt den
        neueren Wert zu ueberschreiben."""
        leer = self.c.get("/api/me/koerper", headers=_kopf("a"))
        etag_leer = leer.headers["ETag"]
        r = self.c.patch("/api/me/koerper", headers={**_kopf("a"), "If-Match": etag_leer},
                         json={"gewicht_kg": 80})
        self.assertEqual(r.status_code, 200)
        etag_alt = r.headers["ETag"]
        self.assertNotEqual(etag_alt, etag_leer)
        self.assertEqual(self.c.get("/api/me/koerper", headers=_kopf("a")).headers["ETag"], etag_alt)
        # parallel schreibt jemand anderes (ohne Bedingung, wie bisher)
        self.c.patch("/api/me/koerper", headers=_kopf("a"), json={"gewicht_kg": 83})
        r = self.c.patch("/api/me/koerper", headers={**_kopf("a"), "If-Match": etag_alt},
                         json={"gewicht_kg": 81})
        self.assertEqual(r.status_code, 412)
        self.assertEqual(self.c.get("/api/me/koerper", headers=_kopf("a")).json()["gewicht_kg"], 83)
        # leerer Stand gilt nicht mehr, sobald eine Zeile existiert
        r = self.c.patch("/api/me/koerper", headers={**_kopf("a"), "If-Match": etag_leer},
                         json={"gewicht_kg": 81})
        self.assertEqual(r.status_code, 412)
        # mit dem aktuellen Stand klappt es, und nur das genannte Feld aendert sich
        self.c.patch("/api/me/koerper", headers=_kopf("a"), json={"groesse_cm": 180})
        g = self.c.get("/api/me/koerper", headers=_kopf("a"))
        r = self.c.patch("/api/me/koerper", headers={**_kopf("a"), "If-Match": g.headers["ETag"]},
                         json={"gewicht_kg": 84})
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.json()["gewicht_kg"], r.json()["groesse_cm"]), (84, 180))
        self.assertNotEqual(r.headers["ETag"], g.headers["ETag"])
        self.assertEqual(self.c.get("/api/me/koerper", headers=_kopf("a")).headers["ETag"],
                         r.headers["ETag"])

    def test_unsinn_abgewiesen(self):
        r = self.c.patch("/api/me/koerper", headers=_kopf("a"), json={"geschlecht": "x"})
        self.assertEqual(r.status_code, 422)

    # Loeschantrag
    def test_antrag_mit_bedenkzeit_und_zuruecknehmen(self):
        r = self.c.post("/api/loeschantrag", headers=_kopf("a"), json={"bestaetigung": "konto loeschen"})
        self.assertEqual(r.status_code, 201)
        j = r.json()
        frist = datetime.fromisoformat(j["faellig_am"]) - datetime.fromisoformat(j["gestellt_am"])
        self.assertEqual(frist, timedelta(days=settings.loeschantrag_bedenkzeit_tage))
        # zweiter Aufruf verschiebt die Frist nicht
        j2 = self.c.post("/api/loeschantrag", headers=_kopf("a"), json={"bestaetigung": "KONTO LOESCHEN"}).json()
        self.assertEqual(j["faellig_am"], j2["faellig_am"])
        r = self.c.delete("/api/loeschantrag", headers=_kopf("a"))
        self.assertIsNone(r.json()["faellig_am"])

    def test_ohne_bestaetigung_nichts(self):
        r = self.c.post("/api/loeschantrag", headers=_kopf("a"), json={"bestaetigung": "ja"})
        self.assertEqual(r.status_code, 400)
        with self.Session() as s:
            self.assertEqual(loeschantraege.faellige(s), [])

    def test_owner_gesperrt(self):
        r = self.c.post("/api/loeschantrag", headers=_kopf(OWNER), json={"bestaetigung": "KONTO LOESCHEN"})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(self.c.get("/api/loeschantrag", headers=_kopf(OWNER)).json()["moeglich"])

    def test_ohne_owner_eintrag_keine_antraege(self):
        settings.owner_sub = ""
        r = self.c.post("/api/loeschantrag", headers=_kopf("a"), json={"bestaetigung": "KONTO LOESCHEN"})
        self.assertEqual(r.status_code, 403)

    def test_faellig_erst_nach_frist_und_fehler_vermerken(self):
        self.c.post("/api/loeschantrag", headers=_kopf("a"), json={"bestaetigung": "KONTO LOESCHEN"})
        with self.Session() as s:
            self.assertFalse(loeschantraege.faellige(s)[0]["faellig"])
            spaeter = datetime.now(timezone.utc) + timedelta(days=8)
            self.assertTrue(loeschantraege.faellige(s, spaeter)[0]["faellig"])
            self.assertTrue(loeschantraege.fehler_vermerken(s, "a", "lager laeuft nicht"))
        j = self.c.get("/api/loeschantrag", headers=_kopf("a")).json()
        self.assertEqual(j["letzter_fehler"], "lager laeuft nicht")


if __name__ == "__main__":
    unittest.main()
