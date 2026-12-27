"""Themen nur fuer die App: die Namen kommen aus der Themendatei, nicht aus dem Code.

Die Hausfassung `themen.json` bleibt privat; stuende ein Themenname im Code,
ginge er mit jedem Quelltext hinaus. Positivkontrolle: ein Thema mit app ja,
briefing nein landet in der Menge. Negativkontrolle: Themen mit briefing ja
oder app nein bleiben draussen.
"""
import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite://")

from app import leser_themen as lt  # noqa: E402
from app.services import abschnitte  # noqa: E402


class TestNurApp(unittest.TestCase):
    def test_menge_folgt_der_themendatei(self):
        erwartet = {k for k, (_, app, briefing) in lt.THEMEN.items() if app and not briefing}
        self.assertEqual(set(abschnitte._NUR_APP), erwartet)

    def test_schalter_einer_fremden_datei(self):
        roh = {"wohnort": "", "themen": {
            "garten": {"name": "Garten", "app": True, "briefing": False},
            "politik": {"name": "Politik", "app": True, "briefing": True},
            "sport": {"name": "Sport", "app": False, "briefing": False},
        }}
        with tempfile.TemporaryDirectory() as d:
            pfad = Path(d) / "themen.json"
            pfad.write_text(json.dumps(roh), encoding="utf-8")
            themen, _ = lt.vorgabe_laden(pfad)
        nur_app = {k for k, (_, app, briefing) in themen.items() if app and not briefing}
        self.assertEqual(nur_app, {"garten"})


if __name__ == "__main__":
    unittest.main()
