"""Notizen mit Lebensdauer ``bis_erledigt`` ablegen, wenn ihre Aufgaben erledigt sind.

Ablegen heisst ``archiviert = True``: die Notiz verschwindet aus der Liste,
bleibt aber mit allen Verknuepfungen auffindbar und laesst sich zurueckholen.
Geloescht wird nie automatisch.

Nur wenn der Aufgaben-Dienst antwortet und JEDE verknuepfte Aufgabe
``erledigt`` meldet. Eine geloeschte Aufgabe (``fehlt``) ist nicht erledigt,
und ohne Antwort bleibt alles, wie es ist: lieber eine Notiz zu lange in der
Liste als eine still weggeraeumt.
"""
from __future__ import annotations

from .aufgaben_stand import stand_fuer
from .models import Notiz


def ablegen_faellig(refs: list[str], stand: dict[str, str] | None) -> bool:
    return bool(refs) and stand is not None and all(stand.get(r) == "erledigt" for r in refs)


def faellig_ablegen(notizen: list[Notiz]) -> list[int]:
    """Setzt ``archiviert`` an den faelligen Notizen und nennt ihre Kennungen. Kein Commit."""
    kandidaten = [n for n in notizen if n.lebensdauer == "bis_erledigt" and not n.archiviert]
    refs = {n.id: [v.ref for v in n.verknuepfungen if v.typ == "aufgabe"] for n in kandidaten}
    stand = stand_fuer({r for rs in refs.values() for r in rs})
    abgelegt = []
    for n in kandidaten:
        if ablegen_faellig(refs[n.id], stand):
            n.archiviert = True
            abgelegt.append(n.id)
    return abgelegt
