"""Leseansicht je Konto (`/api/leser/*`, seit 2026-11-28 in news-api).

Gleicher Vertrag wie vorher in der Engine; die Artikel kommen ueber
`ingest.uebernehmen` in den Pool wie im Betrieb.
"""
import os
import unittest
from datetime import datetime, timedelta, timezone

os.environ.setdefault("DATABASE_URL", "sqlite://")

from fastapi import HTTPException  # noqa: E402

from app import routes_leser as rl  # noqa: E402
from app.auth import Me  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.ingest import uebernehmen  # noqa: E402

A = Me(sub="konto-a")
B = Me(sub="konto-b")


def _zeit(stunden):
    return (datetime.now(timezone.utc) - timedelta(hours=stunden)).isoformat()


def _artikel(i, *, themen=("allgemein",), quelle="tagesschau", story_id=None, stunden=1,
             grundwert=40.0, wohnort=None):
    return {"id": i, "titel": f"Meldung {i}", "titel_rein": f"Meldung {i}", "medium": None,
            "quelle": quelle, "url": f"https://example.invalid/{i}", "kurztext": "Kurz.",
            "bezahlartikel": False, "erschienen": _zeit(stunden), "abgeholt": _zeit(stunden),
            "story_id": story_id, "grundwert": grundwert, "themen": list(themen), "wohnort": wohnort}


class Basis(unittest.TestCase):
    def setUp(self):
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        self.db = SessionLocal()

    def tearDown(self):
        self.db.close()

    def pool(self, *artikel, stories=()):
        uebernehmen(self.db, {"artikel": list(artikel), "stories": list(stories), "gesamt": len(artikel)}, {})
        self.db.commit()

    def artikel(self, me=A, **kw):
        werte = dict(thema=None, nur_ungelesen=False, nur_gemerkt=False, stunden=None, limit=50, offset=0)
        werte.update(kw)
        return rl.artikel(me=me, db=self.db, **werte)

    def stories(self, me=A, **kw):
        werte = dict(thema=None, nur_ungelesen=False, stunden=None, limit=30, offset=0)
        werte.update(kw)
        return rl.stories(me=me, db=self.db, **werte)


class TestProfil(Basis):
    def test_vorgaben_und_schalter(self):
        p = rl.profil_lesen(me=A, db=self.db)
        self.assertTrue(p["themen"]["politik"]["app"])
        self.assertFalse(p["themen"]["sport"]["app"])
        p = rl.profil_aendern(rl.ProfilPatch(themen={"sport": rl.ThemaSchalter(app=True)}), me=A, db=self.db)
        self.assertTrue(p["themen"]["sport"]["app"])
        self.assertFalse(p["themen"]["sport"]["briefing"])

    def test_zeiten_setzen_und_leeren(self):
        rl.profil_aendern(rl.ProfilPatch(briefing_zeiten={"Arbeit": "06:30", "Schule": "07:00"}), me=A, db=self.db)
        p = rl.profil_aendern(rl.ProfilPatch(briefing_zeiten={"Schule": None}), me=A, db=self.db)
        self.assertEqual(p["briefing_zeiten"], {"Arbeit": "06:30"})

    def test_ungueltiges_abgelehnt(self):
        for patch in (rl.ProfilPatch(themen={"fussball": rl.ThemaSchalter(app=True)}),
                      rl.ProfilPatch(briefing_zeiten={"Montag": "06:00"}),
                      rl.ProfilPatch(briefing_zeiten={"Arbeit": "6 Uhr"})):
            with self.assertRaises(HTTPException):
                rl.profil_aendern(patch, me=A, db=self.db)


class TestLesen(Basis):
    def test_abgeschaltetes_thema_unsichtbar_ausser_gewaehlt(self):
        self.pool(_artikel(1), _artikel(2, themen=("sport",)))
        self.assertEqual([a["id"] for a in self.artikel()["artikel"]], [1])
        self.assertEqual([a["id"] for a in self.artikel(thema="sport")["artikel"]], [2])

    def test_story_karte_buendelt_und_heisst_wie_die_story(self):
        self.pool(_artikel(1, story_id=7), _artikel(2, story_id=7, quelle="heise"), _artikel(3),
                  stories=[{"id": 7, "titel": "Die Story", "kurztext": None, "quellen_zahl": 2,
                            "zuletzt": None, "gravierend": False, "hinter_schranke": False}])
        karten = self.stories()["stories"]
        story = next(k for k in karten if k["story_id"] == 7)
        self.assertEqual(story["titel"], "Die Story")
        self.assertEqual(story["quellen_zahl"], 2)
        self.assertEqual(len(story["artikel"]), 2)
        self.assertEqual(len(karten), 2)

    def test_ausserhalb_des_fensters_weg(self):
        self.pool(_artikel(1, stunden=60))
        self.assertEqual(self.artikel()["gesamt"], 0)


class TestZustand(Basis):
    def test_gelesen_gemerkt_je_konto_getrennt(self):
        self.pool(_artikel(1))
        rl.artikel_zustand(1, rl.ZustandPatch(gelesen=True, gemerkt=True), me=A, db=self.db)
        a = self.artikel(me=A)["artikel"][0]
        b = self.artikel(me=B)["artikel"][0]
        self.assertTrue(a["gelesen"] and a["gemerkt"])
        self.assertFalse(b["gelesen"] or b["gemerkt"])
        self.assertEqual(self.artikel(me=A, nur_ungelesen=True)["gesamt"], 0)
        self.assertEqual(self.artikel(me=B, nur_gemerkt=True)["gesamt"], 0)

    def test_daumen_hoch_dann_runter_ergibt_runter(self):
        self.pool(_artikel(1))
        rl.artikel_zustand(1, rl.ZustandPatch(daumen=1), me=A, db=self.db)
        rl.artikel_zustand(1, rl.ZustandPatch(daumen=-1), me=A, db=self.db)
        g = rl.profil_lesen(me=A, db=self.db)["gewichte"]
        self.assertAlmostEqual(g["thema:allgemein"], -0.25)
        self.assertAlmostEqual(g["quelle:tagesschau"], -0.25)

    def test_story_daumen_zaehlt_einmal(self):
        self.pool(_artikel(1, story_id=7, grundwert=50), _artikel(2, story_id=7, grundwert=30))
        rl.story_zustand(7, rl.ZustandPatch(daumen=1, gelesen=True), me=A, db=self.db)
        g = rl.profil_lesen(me=A, db=self.db)["gewichte"]
        self.assertAlmostEqual(g["thema:allgemein"], 0.15 + 0.02)
        self.assertTrue(all(a["gelesen"] for a in self.artikel()["artikel"]))

    def test_story_daumen_nach_wechsel_des_hauptartikels(self):
        """Entfernen nimmt den Daumen am frueheren Hauptartikel zurueck, neu setzen zaehlt einmal."""
        from app.models import FeedItem

        self.pool(_artikel(1, story_id=7, grundwert=50), _artikel(2, story_id=7, grundwert=30))
        rl.story_zustand(7, rl.ZustandPatch(daumen=1), me=A, db=self.db)
        self.db.query(FeedItem).filter(FeedItem.engine_id == 2).update({"grundwert": 60})
        self.db.commit()
        rl.story_zustand(7, rl.ZustandPatch(daumen=0), me=A, db=self.db)
        g = rl.profil_lesen(me=A, db=self.db)["gewichte"]
        self.assertAlmostEqual(g.get("thema:allgemein", 0.0), 0.0)
        rl.story_zustand(7, rl.ZustandPatch(daumen=1), me=A, db=self.db)
        g = rl.profil_lesen(me=A, db=self.db)["gewichte"]
        self.assertAlmostEqual(g["thema:allgemein"], 0.15)

    def test_gemerktes_bleibt_ueber_das_fenster_hinaus(self):
        """Befund 2026-12-12: die App fragt die Merkliste mit 7 Tagen ab,
        und das Fenster schnitt aeltere gemerkte Artikel vor dem Filter ab."""
        self.pool(_artikel(1, stunden=1), _artikel(2, stunden=24 * 20))
        for i in (1, 2):
            rl.artikel_zustand(i, rl.ZustandPatch(gemerkt=True), me=A, db=self.db)
        gemerkt = self.artikel(nur_gemerkt=True, stunden=24 * 7)
        self.assertEqual(sorted(a["id"] for a in gemerkt["artikel"]), [1, 2])
        self.assertEqual(self.artikel(stunden=24 * 7)["gesamt"], 1, "ohne Filter gilt das Fenster")

    def test_zweite_sitzung_verliert_die_erste_aktion_nicht(self):
        """Befund 2026-12-12: Lesen und Merken legten beide den neuen
        Zustand an, der zweite Commit scheiterte am Primaerschluessel."""
        self.pool(_artikel(1))
        from unittest import mock

        from sqlalchemy.orm import Query

        item = self.db.get(rl.FeedItem, 1)
        rl._zustand_setzen(self.db, A.sub, item, "tagesschau", rl.ZustandPatch(gelesen=True))
        self.db.commit()
        # Die zweite Anfrage hatte vor dem Commit der ersten gelesen: kein Zustand.
        with mock.patch.object(Query, "one_or_none", return_value=None):
            rl._zustand_setzen(self.db, A.sub, item, "tagesschau", rl.ZustandPatch(gemerkt=True))
        self.db.commit()
        a = self.artikel()["artikel"][0]
        self.assertTrue(a["gelesen"] and a["gemerkt"])

    def test_unbekannt_404(self):
        with self.assertRaises(HTTPException):
            rl.artikel_zustand(99, rl.ZustandPatch(gelesen=True), me=A, db=self.db)
        with self.assertRaises(HTTPException):
            rl.story_zustand(99, rl.ZustandPatch(gelesen=True), me=A, db=self.db)


if __name__ == "__main__":
    unittest.main()


class TestVolltext(Basis):
    """`/api/leser/artikel/{id}/volltext` reicht den Volltext der Engine durch."""

    def _engine(self, status, daten=None):
        from unittest import mock
        antwort = mock.Mock(status_code=status)
        antwort.json.return_value = daten or {}
        client = mock.MagicMock()
        client.__enter__.return_value.get.return_value = antwort
        return mock.patch.object(rl.httpx, "Client", return_value=client)

    def test_bekannter_artikel_mit_volltext(self):
        self.pool(_artikel(501))
        with self._engine(200, {"volltext": "Ganzer Text.", "url": "https://example.invalid/501"}):
            r = rl.artikel_volltext(501, me=A, db=self.db)
        self.assertEqual(r["volltext"], "Ganzer Text.")

    def test_engine_ohne_volltext_ist_404(self):
        self.pool(_artikel(502))
        with self._engine(404):
            with self.assertRaises(HTTPException) as e:
                rl.artikel_volltext(502, me=A, db=self.db)
        self.assertEqual(e.exception.status_code, 404)

    def test_gegenprobe_fremder_artikel_fragt_die_engine_nicht(self):
        with self._engine(200, {"volltext": "x"}) as client:
            with self.assertRaises(HTTPException) as e:
                rl.artikel_volltext(999, me=A, db=self.db)
        self.assertEqual(e.exception.status_code, 404)
        client.assert_not_called()
