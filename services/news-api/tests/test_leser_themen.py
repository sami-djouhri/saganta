"""Themen-Vorgabe aus Datei (seit 2026-11-28): die Hausfassung bleibt privat,
die Beispieldatei traegt eine neutrale Liste. Die Tests nennen bewusst keinen
Wert der Hausfassung, sonst stuende er ueber die Testdatei wieder im
oeffentlichen Snapshot."""
import json
import tempfile
import unittest
from pathlib import Path

from app import leser_themen as lt


class TestVorgabe(unittest.TestCase):
    def test_beispiel_ist_ladbar_und_neutral(self):
        themen, wohnort = lt.vorgabe_laden(lt.BEISPIEL_DATEI)
        self.assertIn("allgemein", themen)
        self.assertTrue(wohnort)
        if lt.VORGABE_DATEI.exists():
            haus, haus_wohnort = lt.vorgabe_laden(lt.VORGABE_DATEI)
            # Das Beispiel kennt nur Namen, die auch die Engine vergibt, und verraet
            # weder den Wohnort noch die Anzeigenamen der Hausfassung, die ihn tragen.
            self.assertLessEqual(set(themen), set(haus))
            self.assertNotEqual(wohnort, haus_wohnort)
            self.assertFalse(any(haus_wohnort in t[0] for t in themen.values()))

    def test_hausfassung_gewinnt_vor_dem_beispiel(self):
        if not lt.VORGABE_DATEI.exists():
            self.skipTest("Hausfassung fehlt (oeffentlicher Snapshot)")
        self.assertEqual((lt.THEMEN, lt.WOHNORT), lt.vorgabe_laden(lt.VORGABE_DATEI))

    def test_eigene_datei_ueber_pfad(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.json"
            p.write_text(json.dumps({"wohnort": "Testdorf", "themen": {
                "x": {"name": "X", "app": True, "briefing": False}}}))
            self.assertEqual(lt.vorgabe_laden(p), ({"x": ("X", True, False)}, "Testdorf"))


class TestWohnort(unittest.TestCase):
    def test_nur_der_eigene_wohnort_hebt_an(self):
        basis = lt.bewerte(10, None, "q", [], None, {})
        eigen = lt.bewerte(10, None, "q", [], lt.WOHNORT, {})
        fremd = lt.bewerte(10, None, "q", [], lt.WOHNORT + "x", {})
        self.assertGreater(eigen.wert, basis.wert)
        self.assertIn(lt.WOHNORT, eigen.warum)
        self.assertEqual(fremd.wert, basis.wert)


if __name__ == "__main__":
    unittest.main()
