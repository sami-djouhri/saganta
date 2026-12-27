"""Aufgaben aus dem Aufgaben-Dienst: Durchreichen, Projektgrenze, Rechnung, Ausfall.

Sechste Fragerunde (04.11., `docs/RICHTUNG.md`). Der Dienst wird hier durch
einen kleinen Nachbau im Speicher ersetzt (`aufgaben_nachbau.py`).
"""

import os
import tempfile
import unittest
import uuid

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mktemp(suffix='.db')}")
os.environ.setdefault("JWT_SECRET", "test-secret")

from fastapi.testclient import TestClient  # noqa: E402

from app import aufgaben_dienst  # noqa: E402
from app.auth import Me, verify_jwt  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from tests.aufgaben_nachbau import Nachbau  # noqa: E402

app.dependency_overrides[verify_jwt] = lambda: Me(sub="tester", email="t@t")
init_db()
client = TestClient(app)


class Grundlage(unittest.TestCase):
    def setUp(self):
        self.dienst = Nachbau()
        self._alt = aufgaben_dienst.aufruf
        aufgaben_dienst.aufruf = self.dienst

    def tearDown(self):
        aufgaben_dienst.aufruf = self._alt

    def projekt(self, **felder) -> dict:
        r = client.post("/api/projects", json={"name": f"P {uuid.uuid4().hex[:6]}", **felder})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()


class TestDurchreichen(Grundlage):
    def test_anlegen_setzt_das_projekt_selbst(self):
        p = self.projekt()
        r = client.post(f"/api/projects/{p['id']}/aufgaben",
                        json={"titel": "Shop-Update", "projekt": "fremd", "liste_id": "x"})
        self.assertEqual(r.status_code, 201, r.text)
        gesendet = self.dienst.aufrufe[-1][2]["json"]
        self.assertEqual(gesendet["projekt"], p["slug"])
        self.assertNotIn("liste_id", gesendet)
        liste = client.get(f"/api/projects/{p['id']}/aufgaben").json()
        self.assertEqual([a["titel"] for a in liste], ["Shop-Update"])

    def test_aufgabe_eines_anderen_projekts_ist_404(self):
        a, b = self.projekt(), self.projekt()
        aufgabe = client.post(f"/api/projects/{a['id']}/aufgaben", json={"titel": "x"}).json()
        for methode, pfad in (("put", ""), ("post", "/erledigt"), ("post", "/offen"), ("delete", "")):
            kw = {"json": {"titel": "y"}} if methode == "put" else {}
            r = getattr(client, methode)(f"/api/projects/{b['id']}/aufgaben/{aufgabe['id']}{pfad}", **kw)
            self.assertEqual(r.status_code, 404, (methode, pfad))
        self.assertEqual(self.dienst.aufgaben[aufgabe["id"]]["titel"], "x")

    def test_abhaken_aendern_loeschen(self):
        p = self.projekt()
        a = client.post(f"/api/projects/{p['id']}/aufgaben", json={"titel": "x"}).json()
        self.assertTrue(client.post(f"/api/projects/{p['id']}/aufgaben/{a['id']}/erledigt").json()["erledigt"])
        r = client.put(f"/api/projects/{p['id']}/aufgaben/{a['id']}", json={"titel": "neu", "projekt": None})
        self.assertEqual(r.json()["titel"], "neu")
        self.assertEqual(r.json()["projekt"], p["slug"], "umgehaengt wird nicht ueber das ProjectDeck")
        self.assertEqual(client.delete(f"/api/projects/{p['id']}/aufgaben/{a['id']}").status_code, 204)
        self.assertNotIn(a["id"], self.dienst.aufgaben)

    def test_umhaengen_nur_in_ein_eigenes_projekt(self):
        a, b = self.projekt(), self.projekt()
        x = client.post(f"/api/projects/{a['id']}/aufgaben", json={"titel": "Owner-Griff"}).json()
        r = client.post(f"/api/projects/{a['id']}/aufgaben/{x['id']}/umhaengen", json={"nach": "fremd-oder-weg"})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.dienst.aufgaben[x["id"]]["projekt"], a["slug"])
        r = client.post(f"/api/projects/{a['id']}/aufgaben/{x['id']}/umhaengen", json={"nach": a["slug"]})
        self.assertEqual(r.status_code, 422)
        r = client.post(f"/api/projects/{a['id']}/aufgaben/{x['id']}/umhaengen", json={"nach": b["slug"]})
        self.assertEqual((r.status_code, r.json()["id"], r.json()["projekt"]), (200, x["id"], b["slug"]))
        self.assertEqual(self.dienst.aufrufe[-1][2]["json"], {"projekt": b["slug"]})
        # ab jetzt gehoert sie zu b: ueber a nicht mehr erreichbar
        r = client.post(f"/api/projects/{a['id']}/aufgaben/{x['id']}/umhaengen", json={"nach": a["slug"]})
        self.assertEqual(r.status_code, 404)

    def test_umhaengen_aus_fremdem_projekt_ist_404(self):
        r = client.post("/api/projects/999999/aufgaben/x/umhaengen", json={"nach": "y"})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.dienst.aufrufe, [])

    def test_fehler_des_dienstes_kommen_mit_code_an(self):
        p = self.projekt()
        self.assertEqual(client.put(f"/api/projects/{p['id']}/aufgaben/gibtsnicht", json={}).status_code, 404)
        self.dienst.aus = True
        self.assertEqual(client.get(f"/api/projects/{p['id']}/aufgaben").status_code, 503)

    def test_fremdes_projekt_ist_404_ohne_aufruf_am_dienst(self):
        r = client.get("/api/projects/999999/aufgaben")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.dienst.aufrufe, [])


class TestRechnung(Grundlage):
    def test_an_rechnet_mit_den_aufgaben_des_dienstes(self):
        p = self.projekt(deadline_date="2099-01-01")
        client.post(f"/api/projects/{p['id']}/aufgaben", json={"titel": "x", "dauer_min": 90})
        befunde = {f["rule_id"] for f in client.get("/api/findings").json() if f["slug"] == p["slug"]}
        self.assertNotIn("deadline_without_schedulable_tasks", befunde)
        risiko = next(r for r in client.get("/api/deadline-center").json() if r["slug"] == p["slug"])
        self.assertEqual(risiko["total_remaining_minutes"], 90)
        kachel = next(x for x in client.get("/api/projects").json() if x["id"] == p["id"])
        self.assertEqual(kachel["open_tasks"], 1)
        self.assertEqual(kachel["open_high"], 0)

    def test_kachel_zaehlt_hohe_prioritaet(self):
        p = self.projekt()
        for prio in ("hoch", "hoch", "mittel"):
            client.post(f"/api/projects/{p['id']}/aufgaben", json={"titel": "x", "prioritaet": prio})
        kachel = next(x for x in client.get("/api/projects").json() if x["id"] == p["id"])
        self.assertEqual((kachel["open_tasks"], kachel["open_high"]), (3, 2))

    def test_wartende_sind_nicht_planbar(self):
        p = self.projekt(deadline_date="2099-01-01")
        a = client.post(f"/api/projects/{p['id']}/aufgaben", json={"titel": "x"}).json()
        self.dienst.aufgaben[a["id"]]["wartet"] = True
        befunde = {f["rule_id"] for f in client.get("/api/findings").json() if f["slug"] == p["slug"]}
        self.assertIn("deadline_without_schedulable_tasks", befunde)

    def test_ausfall_behauptet_nichts(self):
        """Ohne Antwort weder „kein planbarer Task" noch „entspannt"."""
        p = self.projekt(deadline_date="2099-01-01")
        self.dienst.aus = True
        befunde = {f["rule_id"] for f in client.get("/api/findings").json() if f["slug"] == p["slug"]}
        self.assertNotIn("deadline_without_schedulable_tasks", befunde)
        risiko = next(r for r in client.get("/api/deadline-center").json() if r["slug"] == p["slug"])
        self.assertEqual(risiko["risk_level"], "unknown")
        ki = client.get(f"/api/projects/{p['id']}/ai/deadline-plan").json()
        self.assertTrue(any("nicht erreichbar" in z for z in ki["reasoning"]), ki["reasoning"])


class TestProjektLoeschen(Grundlage):
    def test_aufgaben_fallen_nach_nicht_zugeordnet(self):
        p = self.projekt()
        a = client.post(f"/api/projects/{p['id']}/aufgaben", json={"titel": "bleibt"}).json()
        self.assertEqual(client.delete(f"/api/projects/{p['id']}").status_code, 204)
        self.assertIsNone(self.dienst.aufgaben[a["id"]]["projekt"])

    def test_slug_eines_geloeschten_projekts_wird_nicht_wieder_vergeben(self):
        """Notizbuch und Verknuepfungen haengen am Slug: ein neues Projekt erbt sie nicht."""
        p = self.projekt()
        self.assertEqual(client.delete(f"/api/projects/{p['id']}").status_code, 204)
        neu = client.post("/api/projects", json={"name": p["name"], "slug": p["slug"]}).json()
        self.assertNotEqual(neu["slug"], p["slug"])

    def test_ohne_dienst_bleibt_das_projekt_stehen(self):
        p = self.projekt()
        self.dienst.aus = True
        self.assertEqual(client.delete(f"/api/projects/{p['id']}").status_code, 503)
        self.assertEqual(client.get(f"/api/projects/{p['id']}").status_code, 200)


class TestUebersicht(Grundlage):
    """GET /api/aufgaben: offene Aufgaben aller eigenen Projekte, mit Projekt."""

    def test_traegt_projekt_und_kennt_nur_eigene(self):
        a = self.projekt()
        b = self.projekt()
        client.post(f"/api/projects/{a['id']}/aufgaben", json={"titel": "UA", "prioritaet": "niedrig"})
        client.post(f"/api/projects/{b['id']}/aufgaben", json={"titel": "UB", "prioritaet": "hoch"})
        # Eine Aufgabe mit dem Slug eines fremden oder geloeschten Projekts und
        # eine ohne Projekt stehen in Saganta Aufgaben, nicht hier.
        self.dienst.aufgaben["x"] = {"id": "x", "titel": "fremd", "erledigt": False,
                                     "projekt": "gibt-es-nicht", "prioritaet": "hoch"}
        self.dienst.aufgaben["y"] = {"id": "y", "titel": "lose", "erledigt": False,
                                     "projekt": None, "prioritaet": "hoch"}
        liste = client.get("/api/aufgaben").json()
        titel = [t["titel"] for t in liste]
        self.assertEqual(titel, ["UB", "UA"], "hoch vor niedrig, nur eigene Projekte")
        self.assertEqual(liste[0]["project_id"], b["id"])
        self.assertEqual(liste[0]["project_name"], b["name"])

    def test_ausfall_ist_503(self):
        self.dienst.aus = True
        self.assertEqual(client.get("/api/aufgaben").status_code, 503)


class TestAlteKennung(Grundlage):
    def test_loest_ueber_herkunft_auf_und_nur_im_eigenen_projekt(self):
        p = self.projekt()
        q = self.projekt()
        self.dienst.aufgaben["u"] = {"id": "u", "titel": "alt", "erledigt": False,
                                     "projekt": p["slug"], "herkunft": "projectdeck:42"}
        r = client.get(f"/api/projects/{p['id']}/aufgaben/alt/42")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["id"], "u")
        self.assertEqual(client.get(f"/api/projects/{q['id']}/aufgaben/alt/42").status_code, 404)
        self.assertEqual(client.get(f"/api/projects/{p['id']}/aufgaben/alt/7").status_code, 404)


if __name__ == "__main__":
    unittest.main()


class TestNaechsteAufgabe(Grundlage):
    """Owner 05.12.: die naechste Aktion entsteht aus den Aufgaben."""

    def test_reihenfolge_prioritaet_frist_wartet(self):
        aus = aufgaben_dienst.naechste_aus([
            {"projekt": "p", "titel": "niedrig", "prioritaet": "niedrig"},
            {"projekt": "p", "titel": "hoch spaet", "prioritaet": "hoch", "faellig": "2099-02-01"},
            {"projekt": "p", "titel": "hoch frueh", "prioritaet": "hoch", "faellig": "2099-01-01"},
            {"projekt": "p", "titel": "wartet", "prioritaet": "hoch", "wartet": True},
            {"projekt": "p", "titel": "erledigt", "prioritaet": "hoch", "erledigt": True},
            {"projekt": None, "titel": "ohne Projekt"},
            {"projekt": "q", "titel": "nur wartend", "wartet": True},
        ])
        self.assertEqual(aus, {"p": "hoch frueh", "q": "Wartet: nur wartend"})

    def test_wartet_alles_gilt_die_frueheste_wiedervorlage(self):
        from datetime import date
        jahr = date.today().year
        aus = aufgaben_dienst.naechste_aus([
            {"projekt": "p", "titel": "spaeter", "prioritaet": "hoch", "wartet": True,
             "wartet_bis": f"{jahr + 1}-03-01"},
            {"projekt": "p", "titel": "frueher", "prioritaet": "niedrig", "wartet": True,
             "wartet_bis": f"{jahr + 1}-01-15"},
            {"projekt": "p", "titel": "ohne Datum", "wartet": True},
            {"projekt": "q", "titel": "dieses Jahr", "wartet": True, "wartet_bis": f"{jahr}-12-31"},
        ])
        self.assertEqual(aus, {"p": f"Wartet bis 15.01.{jahr + 1}: frueher",
                               "q": "Wartet bis 31.12.: dieses Jahr"})

    def test_freitext_mit_erledigter_kennung(self):
        offene = {"aaaaaaaa", "bbbbbbbb"}
        f = aufgaben_dienst.erledigte_kennungen
        self.assertEqual(f("Proben (cccccccc), dann Schrott (dddddddd)", offene), ["cccccccc", "dddddddd"])
        self.assertEqual(f("Proben (cccccccc), dann (aaaaaaaa)", offene), [])   # eine ist noch offen
        self.assertEqual(f("Owner: Tresor oeffnen", offene), [])                # nennt keine
        self.assertEqual(f("ganze Kennung cccccccc-1111-2222-3333-444444444444", offene), ["cccccccc"])
        self.assertEqual(f("Proben (cccccccc)", None), [])                      # Dienst antwortet nicht
        self.assertEqual(f(None, offene), [])

    def test_kachel_und_einzelabruf_tragen_sie_ohne_zu_speichern(self):
        p = self.projekt(status="active")
        client.post(f"/api/projects/{p['id']}/aufgaben", json={"titel": "nebenbei", "prioritaet": "niedrig"})
        client.post(f"/api/projects/{p['id']}/aufgaben", json={"titel": "zuerst", "prioritaet": "hoch"})
        kachel = next(x for x in client.get("/api/projects").json() if x["id"] == p["id"])
        self.assertEqual((kachel["naechste_aufgabe"], kachel["next_action"]), ("zuerst", None))
        einzeln = client.get(f"/api/projects/{p['id']}").json()
        self.assertEqual((einzeln["naechste_aufgabe"], einzeln["next_action"]), ("zuerst", None))

    def test_befund_nur_ohne_planbare_aufgabe(self):
        p = self.projekt(status="active")

        def befunde():
            return {f["rule_id"] for f in client.get("/api/findings").json() if f["slug"] == p["slug"]}

        self.assertIn("active_without_next_action", befunde())
        a = client.post(f"/api/projects/{p['id']}/aufgaben", json={"titel": "x"}).json()
        self.assertNotIn("active_without_next_action", befunde())
        self.dienst.aufgaben[a["id"]]["wartet"] = True
        self.assertIn("active_without_next_action", befunde())
        # Mit Wiedervorlage ist der naechste Schritt benannt.
        self.dienst.aufgaben[a["id"]]["wartet_bis"] = "2099-01-15"
        self.assertNotIn("active_without_next_action", befunde())

    def test_befund_freitext_nennt_erledigte_aufgabe(self):
        p = self.projekt(status="active")
        a = client.post(f"/api/projects/{p['id']}/aufgaben", json={"titel": "bauen"}).json()

        def befunde():
            return {f["rule_id"] for f in client.get("/api/findings").json() if f["slug"] == p["slug"]}

        client.patch(f"/api/projects/{p['id']}", json={"next_action": f"Zuerst bauen ({a['id'][:8]})"})
        self.assertNotIn("next_action_names_closed_task", befunde())
        self.dienst.aufgaben[a["id"]]["erledigt"] = True
        self.assertIn("next_action_names_closed_task", befunde())
        self.dienst.aus = True
        self.assertNotIn("next_action_names_closed_task", befunde())

    def test_ausfall_laesst_die_kachel_stehen(self):
        p = self.projekt()
        self.dienst.aus = True
        kachel = next(x for x in client.get("/api/projects").json() if x["id"] == p["id"])
        self.assertIsNone(kachel["naechste_aufgabe"])

    def test_wahl_geht_vor_und_faellt_von_selbst_weg(self):
        """Feld naechste_aufgabe_id (25.12.): vorher entschied bei Gleichstand das Alphabet."""
        p = self.projekt(status="active")
        client.post(f"/api/projects/{p['id']}/aufgaben", json={"titel": "a zuerst nach Alphabet"})
        b = client.post(f"/api/projects/{p['id']}/aufgaben", json={"titel": "b gewaehlt"}).json()

        def stand():
            x = client.get(f"/api/projects/{p['id']}").json()
            return x["naechste_aufgabe"], x["naechste_gewaehlt"]

        self.assertEqual(stand(), ("a zuerst nach Alphabet", False))
        r = client.patch(f"/api/projects/{p['id']}", json={"naechste_aufgabe_id": b["id"]})
        self.assertEqual(r.json()["naechste_aufgabe_id"], b["id"])
        self.assertEqual(stand(), ("b gewaehlt", True))
        kachel = next(x for x in client.get("/api/projects").json() if x["id"] == p["id"])
        self.assertEqual((kachel["naechste_aufgabe"], kachel["naechste_gewaehlt"]), ("b gewaehlt", True))
        akte = client.get(f"/api/projects/{p['id']}/akte").json()["projekt"]
        self.assertEqual((akte["naechste_aufgabe"], akte["naechste_gewaehlt"]), ("b gewaehlt", True))
        # Wartet sie, gilt wieder die errechnete; die Wahl bleibt gespeichert.
        self.dienst.aufgaben[b["id"]]["wartet"] = True
        self.assertEqual(stand(), ("a zuerst nach Alphabet", False))
        self.dienst.aufgaben[b["id"]]["wartet"] = False
        self.assertEqual(stand(), ("b gewaehlt", True))
        self.dienst.aufgaben[b["id"]]["erledigt"] = True
        self.assertEqual(stand(), ("a zuerst nach Alphabet", False))
        # null hebt die Wahl auf.
        r = client.patch(f"/api/projects/{p['id']}", json={"naechste_aufgabe_id": None})
        self.assertIsNone(r.json()["naechste_aufgabe_id"])

    def test_wahl_gilt_nur_im_eigenen_projekt(self):
        aus = aufgaben_dienst.anzeige_je_projekt([
            {"id": "aaaaaaaa-1", "projekt": "p", "titel": "hoch", "prioritaet": "hoch"},
            {"id": "bbbbbbbb-1", "projekt": "p", "titel": "niedrig gewaehlt", "prioritaet": "niedrig"},
            {"id": "cccccccc-1", "projekt": "q", "titel": "q"},
        ], {"p": "bbbbbbbb", "q": "bbbbbbbb-1"})
        self.assertEqual(aus["p"], {"naechste_aufgabe": "niedrig gewaehlt", "naechste_gewaehlt": True})
        self.assertEqual(aus["q"], {"naechste_aufgabe": "q", "naechste_gewaehlt": False})

    def test_wahl_mit_unsinniger_kennung_abgelehnt(self):
        p = self.projekt()
        r = client.patch(f"/api/projects/{p['id']}", json={"naechste_aufgabe_id": "nicht; drop"})
        self.assertEqual(r.status_code, 422)

    def test_akte_traegt_sie_auch(self):
        p = self.projekt(status="active")
        client.post(f"/api/projects/{p['id']}/aufgaben", json={"titel": "in der akte", "prioritaet": "hoch"})
        akte = client.get(f"/api/projects/{p['id']}/akte").json()
        self.assertEqual(akte["projekt"]["naechste_aufgabe"], "in der akte")


class GemeinsamerKlient(unittest.TestCase):
    """Ein Client je Prozess, nicht je Aufruf (Speicherwachstum 12.12.)."""

    def test_ein_klient_auch_aus_vielen_threads(self):
        from concurrent.futures import ThreadPoolExecutor

        from app.config import settings

        alt = aufgaben_dienst._klient
        aufgaben_dienst._klient = None
        try:
            with ThreadPoolExecutor(8) as ex:
                klienten = list(ex.map(lambda _: aufgaben_dienst._gemeinsamer_klient(), range(64)))
            self.assertEqual(len({id(k) for k in klienten}), 1)
            self.assertEqual(str(klienten[0].base_url).rstrip("/"), settings.aufgaben_api_url.rstrip("/"))
            self.assertFalse(klienten[0].is_closed)
        finally:
            if aufgaben_dienst._klient is not None:
                aufgaben_dienst._klient.close()
            aufgaben_dienst._klient = alt
