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

    def test_zuletzt_bewegt_kennt_erledigte_aufgaben(self):
        from app.db import SessionLocal
        from app.models import ProjectLogEintrag

        nur_log = _neu("Lage Nur Logbuch", status="active")
        dach = _neu("Lage Bewegt Dach", status="active")
        kind = _neu("Lage Bewegt Kind", status="active", eltern_ids=[dach["id"]])
        # Die Vermerke vom Anlegen zehn Tage zurueck, sonst bewegt sich alles heute.
        with SessionLocal() as db:
            db.query(ProjectLogEintrag).filter(ProjectLogEintrag.project_id.in_(
                [nur_log["id"], dach["id"], kind["id"]])).update(
                {ProjectLogEintrag.datum: date.today() - timedelta(days=10)}, synchronize_session=False)
            db.commit()
        a = client.post(f"/api/projects/{kind['id']}/aufgaben", json={"titel": "Kind erledigt"}).json()
        client.post(f"/api/projects/{kind['id']}/aufgaben/{a['id']}/erledigt")

        karten = {k["slug"]: k for k in client.get("/api/lage").json()["karten"]}
        self.assertEqual(karten[nur_log["slug"]]["zuletzt_bewegt"], _tag(-10))
        self.assertEqual(karten[dach["slug"]]["zuletzt_bewegt"], str(date.today()))

    def test_zuletzt_bewegt_rechnung(self):
        from app.routes_lage import zuletzt_bewegt

        d = date(2026, 12, 5)
        self.assertEqual(zuletzt_bewegt([d, None], "2026-12-20"), date(2026, 12, 20))
        self.assertEqual(zuletzt_bewegt([date(2026, 12, 24)], "2026-12-20"), date(2026, 12, 24))
        self.assertEqual(zuletzt_bewegt([None], None), None)
        self.assertEqual(zuletzt_bewegt([d], "kaputt"), d)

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
