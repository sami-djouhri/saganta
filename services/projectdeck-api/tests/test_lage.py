"""Die Lage ueber alle Projekte (/api/lage, 2026-12-05)."""

import unittest
from datetime import date, timedelta

from app import nachbarn

from tests.test_akte import BUDGETS, TERMINE, _neu
from tests.test_api import client


def _tag(n: int) -> str:
    return str(date.today() + timedelta(days=n))


class TestLage(unittest.TestCase):
    def test_karte_je_dach_mit_summe_und_schritt_aus_dem_teilbaum(self):
        dach = _neu("Lage Dach", status="active")
        kind = _neu("Lage Kind", status="active", eltern_ids=[dach["id"]])
        alt = _neu("Lage Alt", status="archived")
        client.post(f"/api/projects/{dach['id']}/aufgaben", json={"titel": "Dach mittel"})
        client.post(f"/api/projects/{kind['id']}/aufgaben",
                    json={"titel": "Kind wichtig", "prioritaet": "hoch"})
        client.post(f"/api/projects/{kind['id']}/aufgaben",
                    json={"titel": "Kind ueberfaellig", "faellig": _tag(-3)})
        client.post(f"/api/projects/{kind['id']}/aufgaben",
                    json={"titel": "Kind spaeter", "faellig": _tag(200)})
        client.post(f"/api/projects/{kind['id']}/logbuch", json={"text": "angefangen"})
        TERMINE.append({"id": "lage-t1", "title": "Lage Termin", "start": f"{_tag(2)}T09:00:00",
                        "end": f"{_tag(2)}T10:00:00", "projekt": kind["slug"]})
        BUDGETS[kind["slug"]] = {"projekt": kind["slug"], "budget_cent": 5000, "ausgaben_cent": 1200,
                                 "einnahmen_cent": 0, "rest_cent": 3800, "anzahl_buchungen": 1}

        l = client.get("/api/lage?tage=30").json()
        karten = {k["slug"]: k for k in l["karten"]}
        self.assertIn(dach["slug"], karten)
        self.assertNotIn(kind["slug"], karten)  # steckt in der Karte des Dachs
        self.assertNotIn(alt["slug"], karten)
        k = karten[dach["slug"]]
        self.assertEqual((k["offen"], k["unterprojekte"]), (4, 1))
        self.assertEqual((k["schritt"], k["schritt_projekt"]), ("Kind wichtig", kind["slug"]))
        self.assertEqual(k["naechstes"]["titel"], "Lage Termin")
        self.assertEqual(k["zuletzt_bewegt"], str(date.today()))
        self.assertEqual(k["budget"]["rest_cent"], 3800)

        titel = [z["titel"] for z in l["zeitleiste"]]
        self.assertIn("Kind ueberfaellig", titel)  # ueberfaellige Frist bleibt sichtbar
        self.assertIn("Lage Termin", titel)
        self.assertNotIn("Kind spaeter", titel)  # hinter dem Fenster
        self.assertEqual(l["projekte"][kind["slug"]]["id"], kind["id"])

    def test_freitext_geht_vor(self):
        p = _neu("Lage Freitext", status="active", next_action="Angebot schreiben")
        client.post(f"/api/projects/{p['id']}/aufgaben", json={"titel": "Etwas anderes", "prioritaet": "hoch"})
        k = {k["slug"]: k for k in client.get("/api/lage").json()["karten"]}[p["slug"]]
        self.assertEqual((k["schritt"], k["schritt_projekt"]), ("Angebot schreiben", None))

    def test_ausfall_wird_gesagt(self):
        alt = nachbarn.termine
        nachbarn.termine = lambda *a: None
        try:
            l = client.get("/api/lage").json()
        finally:
            nachbarn.termine = alt
        self.assertTrue(l["termine_fehlen"])


if __name__ == "__main__":
    unittest.main()
