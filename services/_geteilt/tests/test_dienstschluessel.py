"""Dienstschluessel: dauerhaft, an eine Zielgruppe gebunden, ohne Neustart sperrbar."""
import json
import os
import tempfile
import time
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from saganta_dienst import dienstschluessel as ds
from saganta_dienst.auth import Me, baue_pruefer

ZIELGRUPPE = "test-api"
SCHLUESSEL = "sgk_" + "a" * 40


def eintrag(**abweichend):
    e = {"name": "automatik", "sha256": ds.hash_von(SCHLUESSEL), "sub": "owner-1",
         "zielgruppe": ZIELGRUPPE, "gesperrt": False}
    e.update(abweichend)
    return e


class Einstellungen:
    def __init__(self, datei="", erlaubte=()):
        self.jwt_secret = "test-geheimnis-nur-fuer-die-testsuite"
        self.jwt_algorithm = "HS256"
        self.allowed_subs = list(erlaubte)
        self.dienstschluessel_datei = datei


class TestDienstschluessel(unittest.TestCase):
    def setUp(self):
        self.verz = tempfile.TemporaryDirectory()
        self.datei = os.path.join(self.verz.name, "schluessel.json")
        ds._buende.clear()

    def tearDown(self):
        self.verz.cleanup()

    def schreibe(self, inhalt):
        with open(self.datei, "w") as f:
            f.write(inhalt if isinstance(inhalt, str) else json.dumps(inhalt))
        # mtime sicher verschieben, auch auf groben Dateisystemen
        jetzt = time.time() + len(os.listdir(self.verz.name)) + time.monotonic() % 1
        os.utime(self.datei, (jetzt, jetzt))

    def client(self, einstellungen):
        app = FastAPI()
        pruefer = baue_pruefer(zielgruppe=ZIELGRUPPE, einstellungen=einstellungen)

        from fastapi import Depends

        @app.get("/ich")
        async def ich(me: Me = Depends(pruefer)):
            return {"sub": me.sub, "name": me.name, "groups": me.groups}

        return TestClient(app)

    def hole(self, client, token=SCHLUESSEL):
        return client.get("/ich", headers={"Authorization": f"Bearer {token}"})

    def test_gueltiger_schluessel_ergibt_den_eingetragenen_mandanten(self):
        self.schreibe([eintrag()])
        r = self.hole(self.client(Einstellungen(self.datei)))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["sub"], "owner-1")
        self.assertEqual(r.json()["name"], "dienst:automatik")
        self.assertIn("dienst:automatik", r.json()["groups"])

    def test_ohne_datei_gibt_es_den_weg_nicht(self):
        self.assertEqual(self.hole(self.client(Einstellungen(""))).status_code, 401)
        self.assertEqual(self.hole(self.client(Einstellungen(self.datei))).status_code, 401)

    def test_falscher_schluessel_401(self):
        self.schreibe([eintrag()])
        r = self.hole(self.client(Einstellungen(self.datei)), token="sgk_" + "b" * 40)
        self.assertEqual(r.status_code, 401)

    def test_andere_zielgruppe_oeffnet_nichts(self):
        self.schreibe([eintrag(zielgruppe="anderer-dienst")])
        self.assertEqual(self.hole(self.client(Einstellungen(self.datei))).status_code, 401)

    def test_sperre_wirkt_ohne_neustart(self):
        self.schreibe([eintrag()])
        c = self.client(Einstellungen(self.datei))
        self.assertEqual(self.hole(c).status_code, 200)
        self.schreibe([eintrag(gesperrt=True, grund="Selbstheilung")])
        r = self.hole(c)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["detail"], "Service key revoked")

    def test_kaputte_datei_ist_fail_closed(self):
        self.schreibe("{kein json")
        self.assertEqual(self.hole(self.client(Einstellungen(self.datei))).status_code, 401)
        self.schreibe({"keine": "liste"})
        self.assertEqual(self.hole(self.client(Einstellungen(self.datei))).status_code, 401)

    def test_owner_gate_gilt_auch_fuer_schluessel(self):
        self.schreibe([eintrag(sub="fremd")])
        r = self.hole(self.client(Einstellungen(self.datei, erlaubte=["owner-1"])))
        self.assertEqual(r.status_code, 403)

    def test_datei_traegt_nur_den_hash(self):
        self.assertNotIn(SCHLUESSEL, json.dumps([eintrag()]))

    def test_jwt_weg_bleibt_unberuehrt(self):
        from jose import jwt
        self.schreibe([eintrag()])
        t = jwt.encode({"sub": "nutzer-1", "iss": "saganta", "aud": ZIELGRUPPE,
                        "exp": int(time.time()) + 60},
                       "test-geheimnis-nur-fuer-die-testsuite", algorithm="HS256")
        r = self.hole(self.client(Einstellungen(self.datei)), token=t)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["sub"], "nutzer-1")


if __name__ == "__main__":
    unittest.main()
