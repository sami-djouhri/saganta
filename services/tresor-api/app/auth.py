"""JWT-Pruefung fuer den angemeldeten Pfad.

Die Pruefung selbst liegt in ``saganta_dienst.auth`` und ist mit allen anderen
Saganta-Backends geteilt. Hier steht nur, was diesen Dienst ausmacht.

Der ``sub`` aus dem Token ist der Mandantenschluessel: jede Abfrage liest genau
die eine Zeile des Aufrufers. Es gibt keinen Pfad, der einen fremden Tresor
oder eine Liste von Tresoren liefert.
"""
from fastapi import Depends
from saganta_dienst.auth import Me, baue_pruefer

from .config import settings

ERWARTETE_ZIELGRUPPE = "tresor-api"

verify_jwt = baue_pruefer(zielgruppe=ERWARTETE_ZIELGRUPPE, einstellungen=settings)

AktuellerNutzer = Depends(verify_jwt)

__all__ = ["Me", "verify_jwt", "AktuellerNutzer", "ERWARTETE_ZIELGRUPPE"]
