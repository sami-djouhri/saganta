"""Zwei gegenlaeufige Elternaenderungen gleichzeitig (A unter B, B unter A).

Vorher lasen beide Anfragen den kreisfreien Stand, bevor eine schrieb; beide
kamen durch, und A und B fielen aus der Startuebersicht. Laeuft auf der echten
Engine aus app/db.py (SQLite-Datei mit WAL und busy_timeout), zwei Threads mit
eigener Session wie die sync-Endpunkte im Threadpool.
"""

import threading
import unittest

from fastapi import HTTPException

from tests.test_api import client  # noqa: F401  (Umgebung und init_db)

from app import db as dbm
from app import gliederung
from app.models import Project, ProjectEltern


class GegenlaeufigeEltern(unittest.TestCase):
    def setUp(self):
        s = dbm.SessionLocal()
        a = Project(owner="wettlauf", slug="wettlauf-a", name="Wettlauf A")
        b = Project(owner="wettlauf", slug="wettlauf-b", name="Wettlauf B")
        s.add_all([a, b])
        s.commit()
        self.ida, self.idb = a.id, b.id
        s.close()
        self.echt = gliederung.nachfahren

    def tearDown(self):
        gliederung.nachfahren = self.echt
        s = dbm.SessionLocal()
        s.query(ProjectEltern).filter(ProjectEltern.kind_id.in_([self.ida, self.idb])).delete()
        s.query(Project).filter(Project.id.in_([self.ida, self.idb])).delete()
        s.commit()
        s.close()

    def test_nur_eine_kommt_durch(self):
        treffpunkt = threading.Barrier(2)
        echt = self.echt

        def langsam(kinder, start):
            ergebnis = echt(kinder, start)
            # Beide sollen gelesen haben, bevor einer schreibt. Mit der Sperre
            # kommt die zweite nicht bis hierher, dann laeuft die Wartezeit ab.
            try:
                treffpunkt.wait(1.5)
            except threading.BrokenBarrierError:
                pass
            return ergebnis

        gliederung.nachfahren = langsam
        ergebnisse: list[str] = []

        def setze(kind, eltern):
            s = dbm.SessionLocal()
            try:
                gliederung.eltern_setzen(s, s.get(Project, kind), [eltern])
                s.commit()
                ergebnisse.append("ok")
            except HTTPException as e:
                s.rollback()
                ergebnisse.append(f"abgelehnt {e.status_code}")
            except Exception as e:  # noqa: BLE001
                s.rollback()
                ergebnisse.append(f"fehler {e!r}")
            finally:
                s.close()

        t1 = threading.Thread(target=setze, args=(self.ida, self.idb))
        t2 = threading.Thread(target=setze, args=(self.idb, self.ida))
        t1.start()
        t2.start()
        t1.join(20)
        t2.join(20)
        gliederung.nachfahren = echt

        s = dbm.SessionLocal()
        try:
            kanten = set(s.query(ProjectEltern.kind_id, ProjectEltern.eltern_id)
                         .filter(ProjectEltern.kind_id.in_([self.ida, self.idb])).all())
        finally:
            s.close()
        self.assertFalse({(self.ida, self.idb), (self.idb, self.ida)} <= kanten,
                         f"Kreis entstanden: {kanten}, Ergebnisse {ergebnisse}")
        self.assertEqual(sorted(ergebnisse), ["abgelehnt 422", "ok"], ergebnisse)
        self.assertEqual(len(kanten), 1)


if __name__ == "__main__":
    unittest.main()
