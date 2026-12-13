"""Paralleler Erstaufruf: Profil und Zustellung werden nur einmal angelegt.

Zwei Anfragen desselben Kontos lesen beide "keine Zeile", beide legen an, die
zweite scheiterte am Primaerschluessel mit 500. Jetzt nimmt sie die Zeile des
anderen.
"""
import os
import tempfile
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite://")  # vor dem app-Import

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.briefing_models import BriefingProfile, DeliveryConfig  # noqa: E402
from app.db import Base  # noqa: E402
from app.services import briefing_service  # noqa: E402


class TestErstanlageWettlauf(unittest.TestCase):
    def setUp(self):
        self.ordner = tempfile.mkdtemp(prefix="news-wettlauf-")
        self.engine = create_engine(f"sqlite:///{self.ordner}/t.db")
        Base.metadata.create_all(self.engine)
        self.Sitzung = sessionmaker(bind=self.engine, autoflush=False)

    def _mit_vorlauf(self, modell, anlegen):
        """Session, deren erstes get(modell) leer antwortet, waehrend eine
        zweite Session die Zeile genau dann anlegt."""
        db = self.Sitzung()
        echt = db.get
        erster = {"offen": True}

        def get(m, schluessel, *a, **k):
            if m is modell and erster["offen"]:
                erster["offen"] = False
                with self.Sitzung() as andere:
                    andere.add(anlegen(schluessel))
                    andere.commit()
                return None
            return echt(m, schluessel, *a, **k)

        db.get = get
        return db

    def test_profil(self):
        db = self._mit_vorlauf(BriefingProfile, lambda s: BriefingProfile(sub=s, interests=["x"]))
        prof = briefing_service.get_or_create_profile(db, "gerd")
        self.assertEqual(prof.interests, ["x"])
        db.close()

    def test_zustellung(self):
        db = self._mit_vorlauf(DeliveryConfig, lambda s: DeliveryConfig(sub=s, feed_token="vom-anderen"))
        dc = briefing_service.get_or_create_delivery(db, "gerd")
        self.assertEqual(dc.feed_token, "vom-anderen")
        db.close()


if __name__ == "__main__":
    unittest.main()
