"""Artikel aus der Engine in den Pool (`ingest.uebernehmen`, seit 2026-11-28).

Die Antworten sind im Format von `/api/saganta/meldungen` der Engine
(docker/nachrichten, `app/services/saganta_vertrag.py`); die Adressen sind
erfunden (example.invalid).
"""
import json
import os
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite://")

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.ingest import engine_slug, uebernehmen  # noqa: E402
from app.models import EngineStory, FeedItem, FeedSource  # noqa: E402


def _antwort(*artikel, stories=()):
    return {"stand": "2026-11-28T07:00:00+00:00", "gesamt": len(artikel),
            "artikel": list(artikel), "stories": list(stories)}


def _artikel(i, **teil):
    a = {"id": i, "titel": f"Meldung {i} - tagesschau.de", "titel_rein": f"Meldung {i}",
         "medium": "tagesschau.de", "quelle": "tagesschau", "url": f"https://example.invalid/{i}",
         "kurztext": "Kurz.", "bezahlartikel": False, "erschienen": "2026-11-28T05:00:00+00:00",
         "abgeholt": "2026-11-28T06:00:00+00:00", "story_id": None, "grundwert": 40.0,
         "themen": ["allgemein"], "wohnort": None}
    a.update(teil)
    return a


class TestEngineSlug(unittest.TestCase):
    def test_umlaute_umschrieben_und_begrenzt(self):
        self.assertEqual(engine_slug("Süddeutsche Zeitung"), "engine-sueddeutsche-zeitung")
        self.assertEqual(engine_slug(""), "engine-unbenannt")
        self.assertLessEqual(len(engine_slug("x" * 200)), 64)


class TestUebernehmen(unittest.TestCase):
    def setUp(self):
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        self.db = SessionLocal()

    def tearDown(self):
        self.db.close()

    def test_neu_mit_merkmalen_und_quelle(self):
        neu, geaendert = uebernehmen(self.db, _antwort(_artikel(1, wohnort="Musterstadt",
                                                                themen=["lokal"])), {})
        self.db.commit()
        self.assertEqual((neu, geaendert), (1, 0))
        item = self.db.query(FeedItem).one()
        self.assertEqual(item.engine_id, 1)
        self.assertEqual(item.title, "Meldung 1")  # ohne angehaengtes Medium
        self.assertEqual(json.loads(item.themen), ["lokal"])
        self.assertEqual(item.wohnort, "Musterstadt")
        self.assertEqual(self.db.query(FeedSource).one().slug, "engine-tagesschau")

    def test_zweiter_abruf_aktualisiert_statt_doppelt(self):
        uebernehmen(self.db, _antwort(_artikel(1)), {})
        self.db.commit()
        # Die Story-Zuordnung kommt in der Engine erst nach dem Clustern.
        neu, geaendert = uebernehmen(self.db, _antwort(
            _artikel(1, story_id=7),
            stories=[{"id": 7, "titel": "S", "kurztext": None, "quellen_zahl": 2,
                      "zuletzt": None, "gravierend": True, "hinter_schranke": False}]), {})
        self.db.commit()
        self.assertEqual((neu, geaendert), (0, 1))
        self.assertEqual(self.db.query(FeedItem).count(), 1)
        self.assertEqual(self.db.query(FeedItem).one().story_id, 7)
        self.assertTrue(self.db.get(EngineStory, 7).gravierend)

    def test_unveraendert_zaehlt_nicht_als_geaendert(self):
        uebernehmen(self.db, _antwort(_artikel(1)), {})
        self.db.commit()
        self.assertEqual(uebernehmen(self.db, _antwort(_artikel(1)), {}), (0, 0))

    def test_dieselbe_story_auf_zwei_seiten(self):
        """Erster Lauf am 28.11.: UNIQUE constraint failed: engine_stories.id."""
        story = {"id": 7, "titel": "S", "kurztext": None, "quellen_zahl": 2,
                 "zuletzt": None, "gravierend": False, "hinter_schranke": False}
        quellen = {}
        uebernehmen(self.db, _antwort(_artikel(1, story_id=7), stories=[story]), quellen)
        uebernehmen(self.db, _antwort(_artikel(2, story_id=7), stories=[story]), quellen)
        self.db.commit()
        self.assertEqual(self.db.query(EngineStory).count(), 1)

    def test_eine_quelle_fuer_viele_artikel(self):
        uebernehmen(self.db, _antwort(_artikel(1), _artikel(2), _artikel(3, quelle="heise")), {})
        self.db.commit()
        self.assertEqual(self.db.query(FeedSource).count(), 2)
        self.assertEqual(self.db.query(FeedItem).count(), 3)


if __name__ == "__main__":
    unittest.main()
