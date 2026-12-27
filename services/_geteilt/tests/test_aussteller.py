"""Signatur je Aussteller (ES256) an der geteilten Auth-Grenze (Aufgabe 732cecc5).

Geprueft wird, was die Umstellung zusichert: ein Aussteller erreicht nur die
Zielgruppen seiner Kante, ein Schluessel eines anderen Ausstellers hilft nicht,
eine Sperre wirkt ohne Neustart, und der alte HS256-Weg bleibt bis zum Abschalten
unveraendert. Dazu die Verwechslung der Verfahren (ein HS256-Token, das mit dem
oeffentlichen Schluessel als Geheimnis gestempelt ist).
"""
import hashlib
import hmac
import json
import os
import tempfile
import time
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from jose import jwt
from jose.utils import base64url_encode

from saganta_dienst import aussteller
from saganta_dienst.auth import Me, baue_pruefer, pruefe_bearer

GEHEIMNIS = "test-geheimnis-nur-fuer-die-testsuite"
ZIELGRUPPE = "notizen-api"


def schluesselpaar() -> tuple[str, str]:
    privat = ec.generate_private_key(ec.SECP256R1())
    priv_pem = privat.private_bytes(serialization.Encoding.PEM,
                                    serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()).decode()
    pub_pem = privat.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return priv_pem, pub_pem


PRIV_A, PUB_A = schluesselpaar()
PRIV_B, PUB_B = schluesselpaar()


def nutzlast(**abweichend) -> dict:
    jetzt = int(time.time())
    n = {"iss": "saganta", "sub": "nutzer-1", "email": "wer@example.invalid",
         "aud": ZIELGRUPPE, "iat": jetzt, "exp": jetzt + 60}
    n.update(abweichend)
    return {k: v for k, v in n.items() if v is not None}


def es256(kid="kalender-bff", priv=PRIV_A, **abweichend) -> str:
    return aussteller.stempel(nutzlast(**abweichend), kid=kid, privat_pem=priv)


def hs256(**abweichend) -> str:
    return jwt.encode(nutzlast(**abweichend), GEHEIMNIS, algorithm="HS256")


class MitDatei(unittest.TestCase):
    def setUp(self):
        self.zaehler = 0
        self.ordner = tempfile.TemporaryDirectory()
        self.pfad = os.path.join(self.ordner.name, "aussteller.json")
        self.schreibe({
            "kalender-bff": {"oeffentlich": PUB_A, "zielgruppen": [ZIELGRUPPE, "aufgaben-api"]},
            "news-bff": {"oeffentlich": PUB_B, "zielgruppen": ["news-api"]},
        })
        self.bund = aussteller.Ausstellerbund(self.pfad)

    def tearDown(self):
        self.ordner.cleanup()

    def schreibe(self, eintraege, roh: str | None = None):
        with open(self.pfad, "w", encoding="utf-8") as f:
            f.write(roh if roh is not None else json.dumps({"aussteller": eintraege}))
        # mtime sicher weiterdrehen, auch wenn zwei Schreibvorgaenge in dieselbe Sekunde fallen
        self.zaehler += 1
        os.utime(self.pfad, (1_000_000 + self.zaehler, 1_000_000 + self.zaehler))

    def pruefe(self, token, **kw):
        kw.setdefault("ausstellerbund", self.bund)
        return pruefe_bearer(f"Bearer {token}", geheimnis=GEHEIMNIS, algorithmus="HS256",
                             zielgruppe=ZIELGRUPPE, **kw)

    def abgewiesen(self, token, **kw):
        with self.assertRaises(HTTPException) as fang:
            self.pruefe(token, **kw)
        self.assertEqual(fang.exception.status_code, 401)


class Annehmen(MitDatei):
    def test_erlaubter_aussteller(self):
        n = self.pruefe(es256())
        self.assertEqual(n["sub"], "nutzer-1")
        self.assertEqual(n["_aussteller"], "kalender-bff")

    def test_hs256_gilt_weiter(self):
        self.assertEqual(self.pruefe(hs256())["sub"], "nutzer-1")

    def test_hs256_ohne_ausstellerdatei(self):
        self.assertEqual(self.pruefe(hs256(), ausstellerbund=None)["sub"], "nutzer-1")


class Abweisen(MitDatei):
    def test_fremde_kante(self):
        # news-bff darf notizen-api nicht ansprechen, auch mit eigenem gueltigen Schluessel.
        self.abgewiesen(es256(kid="news-bff", priv=PRIV_B))

    def test_unbekannter_aussteller(self):
        self.abgewiesen(es256(kid="niemand"))

    def test_fremder_schluessel_unter_erlaubtem_namen(self):
        # Wer news-bff uebernimmt, kann nicht als kalender-bff stempeln.
        self.abgewiesen(es256(kid="kalender-bff", priv=PRIV_B))

    def test_ohne_ausstellerdatei_kein_es256(self):
        self.abgewiesen(es256(), ausstellerbund=None)

    def test_hs256_abgeschaltet(self):
        self.abgewiesen(hs256(), hs256_erlaubt=False)
        self.assertEqual(self.pruefe(es256(), hs256_erlaubt=False)["sub"], "nutzer-1")

    def test_verwechslung_oeffentlicher_schluessel_als_hmac(self):
        # HS256, gestempelt mit dem oeffentlichen Schluessel als Geheimnis: der alte Weg
        # prueft nur mit jwt_secret, der neue nimmt kein HS256.
        kopf = base64url_encode(b'{"alg":"HS256","typ":"JWT","kid":"kalender-bff"}').decode()
        rumpf = base64url_encode(json.dumps(nutzlast()).encode()).decode()
        sig = hmac.new(PUB_A.encode(), f"{kopf}.{rumpf}".encode(), hashlib.sha256).digest()
        self.abgewiesen(f"{kopf}.{rumpf}.{base64url_encode(sig).decode()}")

    def test_alg_none(self):
        kopf = base64url_encode(b'{"alg":"none","typ":"JWT"}').decode()
        rumpf = base64url_encode(json.dumps(nutzlast()).encode()).decode()
        self.abgewiesen(f"{kopf}.{rumpf}.")

    def test_pflichtfelder_auch_bei_es256(self):
        self.abgewiesen(es256(exp=None))
        self.abgewiesen(es256(iss="fremd"))
        self.abgewiesen(es256(sub=""))

    def test_falsche_zielgruppe(self):
        self.abgewiesen(es256(aud="aufgaben-api"))

    def test_abgelaufen(self):
        self.abgewiesen(es256(exp=int(time.time()) - 5))

    def test_ohne_kid(self):
        token = jwt.encode(nutzlast(), PRIV_A, algorithm="ES256")
        self.abgewiesen(token)


class Datei(MitDatei):
    def test_sperre_wirkt_ohne_neustart(self):
        self.assertEqual(self.pruefe(es256())["sub"], "nutzer-1")
        self.schreibe({"kalender-bff": {"oeffentlich": PUB_A, "zielgruppen": [ZIELGRUPPE],
                                        "gesperrt": True}})
        self.abgewiesen(es256())

    def test_kaputte_datei_schliesst(self):
        self.schreibe(None, roh="{kein json")
        self.abgewiesen(es256())
        # HS256 haengt nicht an der Datei.
        self.assertEqual(self.pruefe(hs256())["sub"], "nutzer-1")

    def test_fehlende_datei_schliesst(self):
        os.remove(self.pfad)
        self.abgewiesen(es256())

    def test_privater_schluessel_als_oeffentlicher_wird_verworfen(self):
        self.schreibe({"kalender-bff": {"oeffentlich": PRIV_A, "zielgruppen": [ZIELGRUPPE]}})
        self.abgewiesen(es256())


class Einstellungen:
    def __init__(self, **felder):
        self.jwt_secret = GEHEIMNIS
        self.jwt_algorithm = "HS256"
        self.allowed_subs = []
        for k, v in felder.items():
            setattr(self, k, v)


class DienstToken(MitDatei):
    def test_es256_mit_eigenem_schluessel(self):
        schluessel = os.path.join(self.ordner.name, "kalender-bff.pem")
        with open(schluessel, "w", encoding="utf-8") as f:
            f.write(PRIV_A)
        e = Einstellungen(aussteller_kid="kalender-bff", aussteller_schluessel_datei=schluessel)
        token = aussteller.dienst_token(e, sub="nutzer-1", email="wer@example.invalid",
                                        zielgruppe=ZIELGRUPPE)
        self.assertEqual(jwt.get_unverified_header(token)["kid"], "kalender-bff")
        self.assertEqual(jwt.get_unverified_header(token)["alg"], "ES256")
        self.assertEqual(self.pruefe(token)["_aussteller"], "kalender-bff")

    def test_ohne_eigenen_schluessel_wie_bisher(self):
        token = aussteller.dienst_token(Einstellungen(), sub="nutzer-1", email="",
                                        zielgruppe=ZIELGRUPPE)
        self.assertEqual(jwt.get_unverified_header(token)["alg"], "HS256")
        self.assertEqual(self.pruefe(token)["sub"], "nutzer-1")

    def test_schluesseldatei_ohne_privaten_schluessel(self):
        falsch = os.path.join(self.ordner.name, "falsch.pem")
        with open(falsch, "w", encoding="utf-8") as f:
            f.write(PUB_A)
        e = Einstellungen(aussteller_kid="kalender-bff", aussteller_schluessel_datei=falsch)
        with self.assertRaises(ValueError):
            aussteller.dienst_token(e, sub="nutzer-1", email="", zielgruppe=ZIELGRUPPE)


class Abhaengigkeit(MitDatei):
    def app(self, **felder):
        e = Einstellungen(aussteller_datei=self.pfad, **felder)
        app = FastAPI()
        pruefer = baue_pruefer(zielgruppe=ZIELGRUPPE, einstellungen=e)

        @app.get("/ich")
        async def ich(me: Me = Depends(pruefer)):
            return {"sub": me.sub}

        return TestClient(app)

    def test_es256_und_hs256_ueber_die_einstellungen(self):
        c = self.app()
        self.assertEqual(c.get("/ich", headers={"Authorization": f"Bearer {es256()}"}).status_code, 200)
        self.assertEqual(c.get("/ich", headers={"Authorization": f"Bearer {hs256()}"}).status_code, 200)

    def test_hs256_aus_ueber_die_einstellungen(self):
        c = self.app(jwt_hs256_erlaubt=False)
        self.assertEqual(c.get("/ich", headers={"Authorization": f"Bearer {hs256()}"}).status_code, 401)
        self.assertEqual(c.get("/ich", headers={"Authorization": f"Bearer {es256()}"}).status_code, 200)


if __name__ == "__main__":
    unittest.main()
