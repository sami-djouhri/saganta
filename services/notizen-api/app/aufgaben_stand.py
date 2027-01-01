"""Stand der verknuepften Aufgaben (offen, erledigt, fehlt) aus dem Aufgaben-Dienst.

Eine Verknuepfung traegt nur Typ, Kennung und eine Kopie des Titels. Ob die
Aufgabe inzwischen erledigt ist, weiss nur der Aufgaben-Dienst. Diese Datei
fragt ihn in einem Aufruf je Antwort (``POST /api/aufgaben/stand``), damit
Liste und Notiz den Fortschritt zeigen koennen.

Fail-soft: antwortet der Dienst nicht, fehlt nur der Stand (``None``), die
Notizen bleiben lesbar. Kurze Frist, weil jede Notizliste darauf wartet.

Token wie in aufgaben-api ``notizen.py``, nur in die andere Richtung:
selbst gestempelt mit dem gemeinsamen ``jwt_secret``, ``aud=aufgaben-api``,
``sub`` des angemeldeten Nutzers, 60 Sekunden gueltig. Der Aufgaben-Dienst
antwortet nur mit dessen eigenen Aufgaben.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

import structlog
from saganta_dienst import aussteller
from saganta_dienst.auth import aktueller_sub

from .config import settings

log = structlog.get_logger()
ZIELGRUPPE = "aufgaben-api"
FRIST_S = 3.0
MAX_IDS = 500


def _token(sub: str) -> str:
    # ES256 mit eigenem Schluessel, sobald aussteller_kid und
    # aussteller_schluessel_datei gesetzt sind, sonst HS256 (732cecc5).
    return aussteller.dienst_token(settings, sub=sub, email="", zielgruppe=ZIELGRUPPE)


def _abrufen(sub: str, ids: list[str]) -> dict[str, bool] | None:
    """Kennung -> erledigt. Unbekannte fehlen im Ergebnis. ``None`` bei Ausfall."""
    anfrage = urllib.request.Request(
        settings.aufgaben_api_url.rstrip("/") + "/api/aufgaben/stand",
        data=json.dumps({"ids": ids}).encode(),
        method="POST",
        headers={"Authorization": f"Bearer {_token(sub)}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(anfrage, timeout=FRIST_S) as antwort:
            zeilen = json.loads(antwort.read())
        return {z["id"]: bool(z["erledigt"]) for z in zeilen}
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        log.warning("aufgaben_stand.nicht_erreichbar", fehler=repr(exc)[:200])
        return None


def stand_fuer(ids: set[str]) -> dict[str, str] | None:
    """Kennung -> ``offen`` | ``erledigt`` | ``fehlt``.

    ``None`` heisst unbekannt: Dienst abgeschaltet (leere Adresse), nicht
    erreichbar oder kein angemeldeter Nutzer. Ohne Kennungen ein leeres dict.
    """
    if not ids:
        return {}
    sub = aktueller_sub.get()
    if not settings.aufgaben_api_url or not sub:
        return None
    gefragt = sorted(ids)[:MAX_IDS]
    erledigt = _abrufen(sub, gefragt)
    if erledigt is None:
        return None
    return {i: ("erledigt" if erledigt[i] else "offen") if i in erledigt else "fehlt" for i in gefragt}
