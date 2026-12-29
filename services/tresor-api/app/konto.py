"""Der Loeschweg dieses Dienstes.

Die Mechanik liegt geteilt in ``saganta_dienst.loeschen``; hier steht nur, was
dieser Dienst ueber sich selbst weiss.

Faellt der Tresor, sind Notizen- und Kontakt-Tresor des Mandanten Rauschen:
deren Schluessel sind unter dem Datenschluessel von hier verpackt. Das ist Teil
des Entwurfs. Beim Loeschen eines Kontos ist es genau das Gewollte.
"""
from __future__ import annotations

from saganta_dienst import loeschen

PLAN = loeschen.Plan(
    dienst="tresor",
    schritte=(
        loeschen.eigene("tresore", warum="verpackte Schluessel"),
    ),
)

if __name__ == "__main__":
    from . import models  # noqa: F401  (fuellt Base.metadata, sonst laufen die Pruefungen blind)
    from .db import Base, SessionLocal

    raise SystemExit(loeschen.als_programm(PLAN, Base.metadata, SessionLocal))
