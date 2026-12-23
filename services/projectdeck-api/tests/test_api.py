"""API-Smoke + Verhaltenstests via TestClient.

Hinweis: Container-Test-Image hat ggf. kein httpx → lokal im venv laufen
.
"""

import os
import tempfile
import unittest

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mktemp(suffix='.db')}")
os.environ.setdefault("JWT_SECRET", "test-secret")

from fastapi.testclient import TestClient  # noqa: E402

from app import aufgaben_dienst  # noqa: E402
from app.auth import Me, verify_jwt  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402

from tests.aufgaben_nachbau import Nachbau  # noqa: E402

app.dependency_overrides[verify_jwt] = lambda: Me(sub="tester", email="t@t")
# Die Aufgaben liegen im Aufgaben-Dienst; hier steht er im Speicher.
aufgaben_dienst.aufruf = Nachbau()
init_db()
client = TestClient(app)


class TestHealth(unittest.TestCase):
    def test_healthz(self):
        self.assertEqual(client.get("/healthz").status_code, 200)

    def test_ready(self):
        r = client.get("/health/ready")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["db"], "ok")


class TestProjectLifecycle(unittest.TestCase):
    def test_create_and_acceptance_examples(self):
        # djouhri.de als Public Project
        r = client.post(
            "/api/projects",
            json={"name": "Djouhri.de", "type": "public", "visibility": "public"},
        )
        self.assertEqual(r.status_code, 201, r.text)
        dj = r.json()
        self.assertEqual(dj["slug"], "djouhri-de")

        # marktdienst als Private Product Candidate
        client.post(
            "/api/projects",
            json={"name": "Marktdienst", "type": "product_candidate", "visibility": "private"},
        )
        # edel-pralinen als Client mit Hard Deadline
        ed = client.post(
            "/api/projects",
            json={
                "name": "edel-pralinen",
                "type": "client",
                "client_id": "edel-pralinen",
                "deadline_date": "2026-07-15",
                "deadline_type": "hard",
            },
        ).json()
        # planbarer Task → erscheint im Deadline Center
        client.post(
            f"/api/projects/{ed['id']}/aufgaben",
            json={"titel": "Shop-Update", "dauer_min": 240},
        )

        dc = client.get("/api/deadline-center").json()
        self.assertTrue(any(x["slug"] == "edel-pralinen" for x in dc))
        # Client+Hard steht vorne
        self.assertEqual(dc[0]["slug"], "edel-pralinen")

    def test_slug_uniqueness(self):
        a = client.post("/api/projects", json={"name": "Doppelt"}).json()
        b = client.post("/api/projects", json={"name": "Doppelt"}).json()
        self.assertNotEqual(a["slug"], b["slug"])

    def test_unbekannter_status_wird_abgelehnt(self):
        self.assertEqual(client.post("/api/projects", json={"name": "Tippfehler", "status": "plannd"}).status_code, 422)
        p = client.post("/api/projects", json={"name": "Status-Test"}).json()
        self.assertEqual(client.patch(f"/api/projects/{p['id']}", json={"status": "aktiv"}).status_code, 422)
        self.assertEqual(client.patch(f"/api/projects/{p['id']}", json={"status": "idea"}).json()["status"], "idea")

    def test_geplant_ist_in_idee_aufgegangen(self):
        """Seit 2026-11-27: ein alter Client schickt noch "planned" und bekommt "idea", keine 422."""
        p = client.post("/api/projects", json={"name": "Alt-Client", "status": "planned"})
        self.assertEqual(p.status_code, 201, p.text)
        self.assertEqual(p.json()["status"], "idea")
        pid = p.json()["id"]
        self.assertEqual(client.patch(f"/api/projects/{pid}", json={"status": "planned"}).json()["status"], "idea")
        self.assertEqual(client.get(f"/api/projects/{pid}").json()["status"], "idea")


class TestEntfernteTeile(unittest.TestCase):
    """Seit 2026-12-22 entfernt (Aufgabe 7c5e2aa5); nur GET milestones bleibt als leerer Uebergang."""

    def test_routen_sind_weg_und_meilensteine_leer(self):
        pid = client.post("/api/projects", json={"name": "Entfernt-Test"}).json()["id"]
        for pfad in ("assets", "reviews", "readiness", "shutdown"):
            self.assertIn(client.get(f"/api/projects/{pid}/{pfad}").status_code, (404, 405), pfad)
        self.assertIn(client.post(f"/api/projects/{pid}/milestones", json={"title": "m"}).status_code, (404, 405))
        self.assertEqual(client.get("/api/focus").status_code, 404)
        r = client.get(f"/api/projects/{pid}/milestones")
        self.assertEqual((r.status_code, r.json()), (200, []))
        self.assertEqual(client.get(f"/api/projects/{pid + 99999}/milestones").status_code, 404)


class TestAuth(unittest.TestCase):
    def test_missing_header_is_401_not_422(self):
        # Ohne dependency_override: echter verify_jwt greift.
        from app.auth import verify_jwt as real_verify

        app.dependency_overrides.pop(verify_jwt, None)
        try:
            r = client.get("/api/projects")
            self.assertEqual(r.status_code, 401, r.text)
        finally:
            app.dependency_overrides[verify_jwt] = lambda: Me(sub="tester", email="t@t")
        _ = real_verify  # nur Import-Sicherung


class TestRules(unittest.TestCase):
    def test_sammelprojekt_braucht_keine_naechste_aktion(self):
        """Eltern ohne naechste Aktion: kein Befund; das Kind ohne bekommt ihn (beide Richtungen)."""
        eltern = client.post("/api/projects", json={"name": "Sammel-Eltern", "status": "active"}).json()
        kind = client.post(
            "/api/projects", json={"name": "Sammel-Kind", "status": "active", "eltern_ids": [eltern["id"]]}
        ).json()
        fs = [f for f in client.get("/api/findings").json() if f["rule_id"] == "active_without_next_action"]
        ids = {f["project_id"] for f in fs}
        self.assertNotIn(eltern["id"], ids)
        self.assertIn(kind["id"], ids)
        dash = [f for f in client.get("/api/dashboard").json()["findings"] if f["rule_id"] == "active_without_next_action"]
        self.assertNotIn(eltern["id"], {f["project_id"] for f in dash})

    def test_review_date_due_triggers_finding(self):
        p = client.post(
            "/api/projects",
            json={"name": "ReviewDate", "status": "active", "review_date": "2020-01-01"},
        ).json()
        fs = client.get("/api/findings").json()
        mine = [f for f in fs if f["project_id"] == p["id"]]
        self.assertTrue(any(f["rule_id"] == "review_overdue" for f in mine))

    def test_sunset_overdue_escalates_to_warn(self):
        p = client.post(
            "/api/projects", json={"name": "Sunset-Past", "sunset_date": "2020-01-01"}
        ).json()
        fs = client.get("/api/findings").json()
        sc = [f for f in fs if f["project_id"] == p["id"] and f["rule_id"] == "shutdown_candidate"]
        self.assertTrue(sc and sc[0]["severity"] == "warn")


class TestPrioritaetInWorten(unittest.TestCase):
    """Seit 2026-11-29 drei Stufen wie im Aufgaben-Dienst; die Zahl bleibt fuer alte Clients."""

    def test_wort_beim_anlegen_und_aendern(self):
        p = client.post("/api/projects", json={"name": "Prio-Wort", "prioritaet": "hoch"}).json()
        self.assertEqual((p["priority"], p["prioritaet"]), (1, "hoch"))
        p = client.patch(f"/api/projects/{p['id']}", json={"prioritaet": "niedrig"}).json()
        self.assertEqual((p["priority"], p["prioritaet"]), (5, "niedrig"))
        p = client.get(f"/api/projects/{p['id']}").json()
        self.assertEqual(p["prioritaet"], "niedrig")

    def test_vorgabe_ist_mittel(self):
        p = client.post("/api/projects", json={"name": "Prio-Vorgabe"}).json()
        self.assertEqual((p["priority"], p["prioritaet"]), (3, "mittel"))

    def test_alte_zahl_rastet_ein(self):
        p = client.post("/api/projects", json={"name": "Prio-Alt", "priority": 2}).json()
        self.assertEqual((p["priority"], p["prioritaet"]), (1, "hoch"))
        p = client.patch(f"/api/projects/{p['id']}", json={"priority": 4}).json()
        self.assertEqual((p["priority"], p["prioritaet"]), (5, "niedrig"))

    def test_wort_schlaegt_zahl_und_falsches_wort_ist_422(self):
        p = client.post("/api/projects", json={"name": "Prio-Beide", "priority": 5, "prioritaet": "hoch"}).json()
        self.assertEqual(p["priority"], 1)
        self.assertEqual(client.patch(f"/api/projects/{p['id']}", json={"prioritaet": "dringend"}).status_code, 422)
        self.assertEqual(client.post("/api/projects", json={"name": "x", "priority": 7}).status_code, 422)

    def test_bestand_wird_beim_start_umgeschrieben(self):
        from sqlalchemy import text

        from app.db import engine

        p = client.post("/api/projects", json={"name": "Prio-Bestand"}).json()
        with engine.begin() as conn:
            conn.execute(text("UPDATE projects SET priority = 4 WHERE id = :i"), {"i": p["id"]})
        init_db()
        self.assertEqual(client.get(f"/api/projects/{p['id']}").json()["priority"], 5)


class TestDashboard(unittest.TestCase):
    def test_dashboard_shape(self):
        d = client.get("/api/dashboard").json()
        self.assertIn("tiles", d)
        self.assertIn("counts", d)
        self.assertIn("client_projects", d["tiles"])


class TestFremdfelder(unittest.TestCase):
    """Ein Tippfehler im Feldnamen faellt nicht mehr wortlos weg.

    Befund und Verfahren: docs/FELDNAMEN_BEFUND.md. Hier wird geprueft, dass die
    Schemas des Dienstes wirklich am Vorfahren haengen; die Mechanik selbst
    testet services/_geteilt/tests/test_eingang.py.
    """

    def setUp(self):
        self._alt = os.environ.get("SAGANTA_FREMDFELDER")
        pid = client.post("/api/projects", json={"name": "Fremdfeld-Test"}).json()["id"]
        self.pid = pid

    def tearDown(self):
        if self._alt is None:
            os.environ.pop("SAGANTA_FREMDFELDER", None)
        else:
            os.environ["SAGANTA_FREMDFELDER"] = self._alt

    def test_jedes_eingangsschema_haengt_am_vorfahren(self):
        # Das Soll kommt aus den Namen, nicht aus einer zweiten Liste: wer ein
        # neues *In oder *Patch von BaseModel ableitet, wird hier rot.
        import inspect

        from pydantic import BaseModel
        from saganta_dienst.eingang import Eingang

        from app import schemas

        eingaenge = [
            n for n, k in inspect.getmembers(schemas, inspect.isclass)
            if issubclass(k, BaseModel) and k.__module__ == schemas.__name__
            and (n.endswith("In") or n.endswith("Patch"))
        ]
        self.assertGreaterEqual(len(eingaenge), 5)
        ohne = [n for n in eingaenge if not issubclass(getattr(schemas, n), Eingang)]
        self.assertEqual(ohne, [])

    def test_melden_nimmt_an_und_schreibt_eine_zeile(self):
        os.environ["SAGANTA_FREMDFELDER"] = "melden"
        with self.assertLogs("uvicorn.error", level="WARNING") as log:
            r = client.patch(f"/api/projects/{self.pid}", json={"next_action": "weiter", "next_acton": "x"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["next_action"], "weiter")
        self.assertIn("ProjectPatch", "\n".join(log.output))

    def test_ablehnen_gibt_422_und_aendert_nichts(self):
        os.environ["SAGANTA_FREMDFELDER"] = "ablehnen"
        with self.assertLogs("uvicorn.error", level="WARNING"):
            r = client.patch(f"/api/projects/{self.pid}", json={"next_action": "weiter", "next_acton": "x"})
        self.assertEqual(r.status_code, 422)
        self.assertIn("next_acton", r.text)
        self.assertNotEqual(client.get(f"/api/projects/{self.pid}").json()["next_action"], "weiter")

    def test_ablehnen_trifft_auch_das_anlegen(self):
        # Der erste Fall im Befund war ein Anlegen (due_date statt target_date).
        os.environ["SAGANTA_FREMDFELDER"] = "ablehnen"
        with self.assertLogs("uvicorn.error", level="WARNING"):
            r = client.post("/api/projects", json={"name": "Fremdfeld-Anlegen", "due_date": "2026-12-01"})
        self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
