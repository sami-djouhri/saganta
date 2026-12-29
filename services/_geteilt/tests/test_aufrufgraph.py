"""Ausstellerdatei gegen den Aufrufgraphen im Code (Aufgabe 732cecc5, Welle 1).

Die Kanten in ``infra/aussteller/aussteller.json`` entscheiden nach dem Umstieg
auf ES256, welcher Dienst welchen anderen ansprechen darf. Eine fehlende Kante
heisst 401 im Betrieb, eine ueberzaehlige eine liegengebliebene Berechtigung.
Beides soll in der CI rot werden, nicht erst beim Ausrollen.

Laeuft gegen den Quellbaum (``scripts/ci-tests.sh``). Im Dienst-Image fehlen
``scripts/`` und ``infra/``; dort wird uebersprungen, statt falsch gruen zu sein.
"""
import copy
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

from saganta_dienst import aussteller

# ci-tests.sh testet in einer Kopie des Dienstordners und reicht die Wurzel durch.
WURZEL = Path(os.environ.get("SAGANTA_WURZEL") or Path(__file__).resolve().parents[3])
SKRIPT = WURZEL / "scripts" / "aufrufgraph.py"


def _lade_skript():
    spec = importlib.util.spec_from_file_location("aufrufgraph", SKRIPT)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


@unittest.skipUnless(SKRIPT.exists(), "Quellbaum fehlt (Lauf im Image)")
class AufrufgraphTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ag = _lade_skript()
        cls.kanten, cls.ziele = cls.ag.graph()
        cls.datei = cls.ag.lies_datei()

    def test_datei_passt_zum_code(self):
        befunde = self.ag.abweichungen(self.kanten, self.datei)
        self.assertEqual(befunde, [], "\n".join(befunde)
                         + "\nAbgleich: python3 scripts/aufrufgraph.py, dann --schreiben")

    def test_graph_ist_nicht_leer(self):
        # Positivkontrolle: findet die Suche nichts mehr (Pfad, Muster), waere
        # eine leere Datei gegen einen leeren Graphen ebenfalls "passend".
        self.assertGreaterEqual(len(self.ziele), 5)
        self.assertGreaterEqual(len(self.kanten), 10)
        self.assertIn("notizen-api", self.kanten.get("aufgaben-api", {}))
        self.assertIn("tresor-api", self.kanten.get("notizen-api", {}))

    def test_fehlende_und_ueberzaehlige_kante_werden_gemeldet(self):
        datei = copy.deepcopy(self.datei)
        eintrag = datei["aussteller"]["aufgaben-api"]
        eintrag["zielgruppen"] = [z for z in eintrag["zielgruppen"] if z != "notizen-api"]
        eintrag["zielgruppen"].append("tresor-api")
        befunde = self.ag.abweichungen(self.kanten, datei)
        self.assertTrue(any(b.startswith("FEHLT   aufgaben-api -> notizen-api") for b in befunde))
        self.assertTrue(any(b.startswith("ZUVIEL  aufgaben-api -> tresor-api") for b in befunde))

    def test_kommentarzeile_ist_keine_kante(self):
        with tempfile.TemporaryDirectory() as tmp:
            dienst = Path(tmp) / "services" / "probe-api" / "app"
            dienst.mkdir(parents=True)
            (dienst / "auth.py").write_text('EXPECTED_AUDIENCE = "probe-api"\n')
            (dienst / "ruf.py").write_text(
                'import jwt\n'
                '# frueher: "aufgaben-api"\n'
                'Z = "notizen-api"\n'
                'jwt.encode({}, "x")\n')
            (Path(tmp) / "services" / "notizen-api" / "app").mkdir(parents=True)
            (Path(tmp) / "services" / "notizen-api" / "app" / "auth.py").write_text(
                'ERWARTETE_ZIELGRUPPE = "notizen-api"\n')
            (Path(tmp) / "services" / "aufgaben-api" / "app").mkdir(parents=True)
            (Path(tmp) / "services" / "aufgaben-api" / "app" / "auth.py").write_text(
                'EXPECTED_AUDIENCE = "aufgaben-api"\n')
            alt = self.ag.WURZEL
            try:
                self.ag.WURZEL = Path(tmp)
                kanten, _ = self.ag.graph()
            finally:
                self.ag.WURZEL = alt
        self.assertEqual(set(kanten.get("probe-api", {})), {"notizen-api"})

    def test_schreiben_behaelt_schluessel_und_sperre(self):
        datei = copy.deepcopy(self.datei)
        datei["aussteller"]["news"]["oeffentlich"] = "-----BEGIN PUBLIC KEY-----\nx\n"
        datei["aussteller"]["news"]["gesperrt"] = True
        neu = self.ag.schreiben(self.kanten, datei)
        self.assertTrue(neu["aussteller"]["news"]["oeffentlich"].startswith("-----BEGIN PUBLIC"))
        self.assertTrue(neu["aussteller"]["news"]["gesperrt"])

    def test_datei_traegt_keinen_privaten_schluessel(self):
        text = self.ag.DATEI.read_text(encoding="utf-8")
        self.assertNotIn("PRIVATE", text)

    def test_ohne_oeffentlichen_schluessel_gilt_kein_es256(self):
        # Solange "oeffentlich" leer ist, muss der Bund jeden ES256-Versuch
        # dieses Ausstellers abweisen (fail closed), auch auf einer erlaubten Kante.
        bund = aussteller.Ausstellerbund(str(self.ag.DATEI))
        for kid, eintrag in json.loads(self.ag.DATEI.read_text())["aussteller"].items():
            if eintrag["oeffentlich"]:
                continue
            with self.assertRaises(aussteller.Unbekannt):
                bund.schluessel(kid, eintrag["zielgruppen"][0])


if __name__ == "__main__":
    unittest.main()
