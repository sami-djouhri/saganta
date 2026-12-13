"""Zwei erste Abrufe zugleich legen die Startlisten nur einmal an, ohne 500."""
from app import routes
from app.db import SessionLocal
from app.models import Liste, ListenAngelegt
from sqlalchemy import func, select


class _Me:
    sub = "wettlauf"


def test_startlisten_parallel_kein_fehler_und_nur_einmal():
    db = SessionLocal()
    echt = db.get
    offen = {"ja": True}

    def get(modell, schluessel, *a, **k):
        # Der andere Abruf legt genau zwischen Lesen und Schreiben an.
        if modell is ListenAngelegt and offen["ja"]:
            offen["ja"] = False
            andere = SessionLocal()
            routes._startlisten(andere, _Me())
            andere.close()
            return None
        return echt(modell, schluessel, *a, **k)

    db.get = get
    routes._startlisten(db, _Me())
    db.close()

    with SessionLocal() as s:
        anzahl = s.scalar(select(func.count()).select_from(Liste).where(Liste.owner_sub == "wettlauf"))
    assert anzahl == len(routes.STARTLISTEN)
