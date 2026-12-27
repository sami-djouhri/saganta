"""Der Loeschweg dieses Dienstes.

Die Mechanik liegt geteilt in ``saganta_dienst.loeschen``; hier steht nur, was
dieser Dienst ueber sich selbst weiss. Zu den zwei Einstiegen (Route fuer den
Aufrufer, Programm fuer verwaiste Bestaende) siehe den Modulkopf dort.
"""

from __future__ import annotations

from saganta_dienst import loeschen

PLAN = loeschen.Plan(
    dienst="shell",
    schritte=(
        loeschen.eigene("user_settings", spalte="sub", warum="Oberflaechen-Einstellungen"),
        loeschen.eigene("koerper", spalte="sub", warum="Geburtsdatum, Groesse, Gewicht, Koerperfett"),
        # Zuletzt: solange der Lauf nicht durch ist, bleibt der Antrag sichtbar.
        loeschen.eigene("loeschantrag", spalte="sub", warum="der Antrag selbst"),
    ),
)


if __name__ == "__main__":
    from . import models  # noqa: F401  (fuellt Base.metadata, sonst laufen die Pruefungen blind)
    from .db import Base, SessionLocal

    raise SystemExit(loeschen.als_programm(PLAN, Base.metadata, SessionLocal))
