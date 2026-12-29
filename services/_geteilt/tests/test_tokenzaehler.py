"""Zaehler je Token-Verfahren am Empfaenger (Grundlage fuers Abschalten von HS256).

Der Zaehler entscheidet nichts, er liefert die Messung, nach der jemand
``jwt_hs256_erlaubt = False`` setzt. Falsch waere er auf zwei Arten, und beide
pruefen die Tests: er zaehlt abgelehnte Token mit (dann sieht ein Dienst, an dem
nur noch Muell mit HS256 ankommt, nie „abschaltbar“ aus), oder er verschweigt
ein Verfahren (dann sieht er abschaltbar aus, obwohl noch jemand HS256 schickt).
"""
import logging
import unittest

from fastapi import HTTPException

from saganta_dienst import tokenzaehler
from test_aussteller import ZIELGRUPPE, MitDatei, es256, hs256


class Zaehlen(unittest.TestCase):
    def setUp(self):
        tokenzaehler._zuruecksetzen()

    def zeilen(self, schritte):
        with self.assertLogs("saganta_dienst.tokenzaehler", logging.INFO) as fang:
            for ziel, verfahren, t in schritte:
                tokenzaehler.zaehle(ziel, verfahren, jetzt=t)
            tokenzaehler.log.info("ende")
        return [z.split(":", 2)[-1] for z in fang.output][:-1]

    def test_erstes_token_je_verfahren_wird_gemeldet(self):
        z = self.zeilen([("a", "HS256", 0), ("a", "HS256", 1), ("a", "ES256:x", 2)])
        self.assertEqual(z, ["Token-Verfahren neu (a): HS256", "Token-Verfahren neu (a): ES256:x"])

    def test_zusammenfassung_nach_dem_abstand(self):
        a = tokenzaehler.ABSTAND
        z = self.zeilen([("a", "HS256", 0), ("a", "HS256", 10), ("a", "ES256:x", 20),
                         ("b", "HS256", 30), ("a", "HS256", a + 1)])
        self.assertIn(f"Token-Verfahren (a) in {int(a) + 1} s: ES256:x=1 HS256=2", z)
        self.assertIn(f"Token-Verfahren (b) in {int(a) + 1} s: HS256=1", z)

    def test_neues_fenster_beginnt_mit_dem_ausloeser(self):
        a = tokenzaehler.ABSTAND
        z = self.zeilen([("a", "HS256", 0), ("a", "HS256", a), ("a", "HS256", 2 * a)])
        # Das ausloesende Token gehoert ins neue Fenster, nicht ins gemeldete.
        self.assertEqual(z[1:], [f"Token-Verfahren (a) in {int(a)} s: HS256=1"] * 2)

    def test_vor_dem_abstand_keine_zusammenfassung(self):
        z = self.zeilen([("a", "HS256", 0), ("a", "HS256", tokenzaehler.ABSTAND - 1)])
        self.assertEqual(z, ["Token-Verfahren neu (a): HS256"])

    def test_name_je_aussteller(self):
        self.assertEqual(tokenzaehler.name_fuer("ES256", "aufgaben-api"), "ES256:aufgaben-api")
        self.assertEqual(tokenzaehler.name_fuer("HS256", None), "HS256")


class AmEingang(MitDatei):
    """Was ``pruefe_bearer`` wirklich zaehlt."""

    def setUp(self):
        super().setUp()
        tokenzaehler._zuruecksetzen()

    def stand(self):
        return dict(tokenzaehler._zaehler)

    def test_beide_verfahren_getrennt_mit_aussteller(self):
        self.pruefe(es256())
        self.pruefe(hs256())
        self.pruefe(hs256())
        self.assertEqual(self.stand(), {(ZIELGRUPPE, "ES256:kalender-bff"): 1,
                                        (ZIELGRUPPE, "HS256"): 2})

    def test_abgelehnte_token_zaehlen_nicht(self):
        for kaputt in (hs256(aud="fremd-api"), es256(kid="unbekannt"), hs256(exp=None)):
            with self.assertRaises(HTTPException):
                self.pruefe(kaputt)
        self.assertEqual(self.stand(), {})

    def test_owner_gate_403_zaehlt_nicht(self):
        with self.assertRaises(HTTPException) as fang:
            self.pruefe(hs256(), erlaubte_subs=["jemand-anderes"])
        self.assertEqual(fang.exception.status_code, 403)
        self.assertEqual(self.stand(), {})

    def test_hs256_aus_zaehlt_nicht(self):
        with self.assertRaises(HTTPException):
            self.pruefe(hs256(), hs256_erlaubt=False)
        self.pruefe(es256(), hs256_erlaubt=False)
        self.assertEqual(self.stand(), {(ZIELGRUPPE, "ES256:kalender-bff"): 1})


if __name__ == "__main__":
    unittest.main()
