"""Logbuch, Zeit und Wochenbudget je Projekt (2026-11-30)."""

import unittest
from datetime import date, datetime, timedelta

from app import nachbarn, zeit
from app.util import today

from tests import test_akte  # noqa: F401  (setzt die Nachbarn als Attrappen)
from tests.test_akte import TERMINE, _neu
from tests.test_api import client


class TestZeitRechnung(unittest.TestCase):
    HEUTE = date(2026, 11, 26)  # Donnerstag, Woche ab 23.11.

    def test_wochen_termine_und_aufgaben(self):
        termine = [
            {"start": "2026-11-24T10:00:00", "end": "2026-11-24T11:30:00"},  # geleistet, 90
            {"start": "2026-11-28T10:00:00", "end": "2026-11-28T12:00:00"},  # kommt noch, 120
            {"start": "2026-11-17T09:00:00", "end": "2026-11-17T10:00:00"},  # Vorwoche, 60
            {"start": "2026-11-25", "end": "2026-11-26", "all_day": True},    # zaehlt nicht
        ]
        erledigt = [
            {"erledigt_am": "2026-11-25T08:00:00+00:00", "dauer_min": 30},
            {"erledigt_am": "2026-11-18T08:00:00+00:00"},                    # ohne Dauer
            {"erledigt_am": "2026-11-18T09:00:00+00:00",
             "start": "2026-11-18T07:00:00", "ende": "2026-11-18T07:45:00"},  # 45 aus Start/Ende
        ]
        offen = [{"tag": "2026-11-27", "dauer_min": 60}, {"tag": "2026-12-02", "dauer_min": 60}]
        r = zeit.auswerten(self.HEUTE, 3, 300, termine, erledigt, offen,
                           jetzt=datetime(2026, 11, 26, 12, 0))
        self.assertEqual([w["von"] for w in r["wochen"]], ["2026-11-09", "2026-11-16", "2026-11-23"])
        self.assertEqual(r["wochen"][1], {"von": "2026-11-16", "woche": "2026-W47",
                                          "termine_min": 60, "aufgaben_min": 45, "summe_min": 105})
        self.assertEqual(r["wochen"][2]["summe_min"], 120)  # 90 Termin + 30 Aufgabe
        self.assertEqual(r["diese_woche"], {"geleistet_min": 120, "verplant_min": 270, "frei_min": 30})
        self.assertEqual(r["ohne_dauer"], 1)
        self.assertEqual(r["schnitt_min"], 52)  # (0 + 105) / 2
        self.assertEqual(r["letzte_arbeit"], "2026-11-25")

    def test_ohne_budget_kein_frei(self):
        r = zeit.auswerten(self.HEUTE, 1, 0, [], [], [])
        self.assertIsNone(r["diese_woche"]["frei_min"])
        self.assertIsNone(r["letzte_arbeit"])

    def test_vergessenes_ende_ist_gedeckelt(self):
        t = {"start": "2026-11-24T10:00:00", "end": "2026-11-27T10:00:00"}
        self.assertEqual(zeit.termin_minuten(t), zeit.TERMIN_HOECHSTENS_MIN)


class TestLogbuch(unittest.TestCase):
    def test_vermerke_eintraege_und_erledigte(self):
        p = _neu("Logbuch Garten", status="idea")
        pid = p["id"]
        client.patch(f"/api/projects/{pid}", json={"status": "active", "next_action": "Beete planen"})
        client.patch(f"/api/projects/{pid}", json={"weekly_time_budget_minutes": 180})
        client.patch(f"/api/projects/{pid}", json={"weekly_time_budget_minutes": 180})  # keine Aenderung
        m = client.post(f"/api/projects/{pid}/milestones", json={"title": "Hochbeet steht"}).json()
        client.patch(f"/api/projects/{pid}/milestones/{m['id']}", json={"status": "done"})
        a = client.post(f"/api/projects/{pid}/aufgaben", json={"titel": "Erde holen", "dauer_min": 40}).json()
        client.post(f"/api/projects/{pid}/aufgaben/{a['id']}/erledigt")
        r = client.post(f"/api/projects/{pid}/logbuch", json={"text": "Entschieden: Laerche statt Kiefer"})
        self.assertEqual(r.status_code, 201, r.text)
        eigen = r.json()

        lb = client.get(f"/api/projects/{pid}/logbuch").json()
        arten = sorted(e["art"] for e in lb["eintraege"])
        self.assertEqual(arten, ["angelegt", "budget", "eintrag", "erledigt", "meilenstein", "schritt", "status"])
        status = next(e for e in lb["eintraege"] if e["art"] == "status")
        self.assertEqual((status["alt"], status["neu"]), ("idea", "active"))
        erledigt = next(e for e in lb["eintraege"] if e["art"] == "erledigt")
        self.assertEqual((erledigt["text"], erledigt["dauer_min"]), ("Erde holen", 40))
        self.assertFalse(lb["aufgaben_fehlen"])

        # Eigene Eintraege lassen sich loeschen, Vermerke nicht.
        vermerk = next(e for e in lb["eintraege"] if e["art"] == "status")
        self.assertEqual(client.delete(f"/api/projects/{pid}/logbuch/{vermerk['id'][1:]}").status_code, 409)
        self.assertEqual(client.delete(f"/api/projects/{pid}/logbuch/{eigen['id'][1:]}").status_code, 204)

    def test_fremdes_projekt_404(self):
        self.assertEqual(client.get("/api/projects/999999/logbuch").status_code, 404)

    def test_leerer_eintrag_abgelehnt(self):
        p = _neu("Logbuch Leer")
        self.assertEqual(client.post(f"/api/projects/{p['id']}/logbuch", json={"text": ""}).status_code, 422)


class TestZeitRoute(unittest.TestCase):
    def test_oberprojekt_zaehlt_unterprojekte_und_ihr_budget(self):
        dach = _neu("Zeit Dach")
        kind = _neu("Zeit Kind", eltern_ids=[dach["id"]])
        client.patch(f"/api/projects/{kind['id']}", json={"weekly_time_budget_minutes": 120})
        gestern = (today() - timedelta(days=1)) if today().weekday() else today()
        TERMINE.append({"id": "z1", "title": "Arbeit", "projekt": kind["slug"],
                        "start": f"{gestern}T00:00:00", "end": f"{gestern}T01:00:00"})
        r = client.get(f"/api/projects/{dach['id']}/zeit?wochen=4").json()
        self.assertEqual(r["budget_min"], 120)
        self.assertEqual(r["budget_eigen"], 0)
        self.assertEqual(len(r["wochen"]), 4)
        self.assertEqual(r["diese_woche"]["verplant_min"], 60)
        self.assertFalse(r["termine_fehlen"])

        wb = client.get("/api/wochenbudget").json()
        zeile = next(z for z in wb["projekte"] if z["slug"] == kind["slug"])
        self.assertEqual((zeile["budget_min"], zeile["verplant_min"], zeile["frei_min"]), (120, 60, 60))
        self.assertNotIn(dach["slug"], [z["slug"] for z in wb["projekte"]])

    def test_kalender_weg_wird_gesagt(self):
        p = _neu("Zeit Ausfall")
        alt = nachbarn.termine
        nachbarn.termine = lambda *a: None
        try:
            r = client.get(f"/api/projects/{p['id']}/zeit").json()
        finally:
            nachbarn.termine = alt
        self.assertTrue(r["termine_fehlen"])


if __name__ == "__main__":
    unittest.main()
