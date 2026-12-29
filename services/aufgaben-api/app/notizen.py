"""Verknuepfungen in den Notizen abraeumen, wenn eine Aufgabe geloescht wird,
und erledigte Aufgaben melden, damit Notizen mit Lebensdauer ``bis_erledigt``
abgelegt werden.

Der Notizen-Dienst speichert zu jeder Verknuepfung nur Typ, Kennung und eine
Kopie der Beschriftung. Loeschte man eine Aufgabe, blieb die Verknuepfung an
der Notiz stehen und zeigte auf nichts (gemeldet 2026-11-21). Geloescht wird
aus drei Oberflaechen (Web, App, ProjectDeck), deshalb raeumt dieser Dienst
selbst ab und nicht jede Oberflaeche fuer sich.

Token wie in `kalender.py`: selbst gestempelt, `aud=notizen-api`, `sub` nur
aus dem geprueften Token der Anfrage, 60 Sekunden gueltig.
Im Hintergrund und fail-soft: das Loeschen der Aufgabe haengt nicht an den
Notizen. Scheitert der Aufruf, steht es im Log; die Notizen-Oberflaeche bietet
am X der Verknuepfung das Entfernen weiter an.
"""
from __future__ import annotations

import httpx
import structlog
from fastapi import BackgroundTasks
from saganta_dienst import aussteller

from .auth import Me
from .config import settings

log = structlog.get_logger()
ZIELGRUPPE = "notizen-api"


def _token(me: Me) -> str:
    # Pilotkante fuer ES256 je Aussteller (732cecc5): mit aussteller_kid und
    # aussteller_schluessel_datei stempelt der Dienst mit eigenem Schluessel,
    # sonst wie bisher HS256 mit jwt_secret. Nutzlast in beiden Faellen gleich.
    return aussteller.dienst_token(settings, sub=me.sub, email=me.email, zielgruppe=ZIELGRUPPE)


def _abraeumen(me: Me, aufgabe_id: str) -> None:
    if not settings.notizen_api_url:
        return
    try:
        with httpx.Client(base_url=settings.notizen_api_url, timeout=10.0) as klient:
            antwort = klient.delete(
                "/api/notizen/verknuepft",
                params={"typ": "aufgabe", "ref": aufgabe_id},
                headers={"Authorization": f"Bearer {_token(me)}"},
            )
        antwort.raise_for_status()
        entfernt = antwort.json().get("entfernt", 0)
        if entfernt:
            log.info("notizen.verknuepfung_entfernt", anzahl=entfernt)
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("notizen.nicht_abgeraeumt", fehler=repr(exc)[:200])


def vormerken(hintergrund: BackgroundTasks, me: Me, aufgabe_id: str) -> None:
    hintergrund.add_task(_abraeumen, me, aufgabe_id)


def _erledigt_melden(me: Me, aufgabe_id: str) -> None:
    if not settings.notizen_api_url:
        return
    try:
        with httpx.Client(base_url=settings.notizen_api_url, timeout=10.0) as klient:
            antwort = klient.post(
                "/api/notizen/aufgabe-erledigt",
                params={"ref": aufgabe_id},
                headers={"Authorization": f"Bearer {_token(me)}"},
            )
        antwort.raise_for_status()
        abgelegt = antwort.json().get("abgelegt", [])
        if abgelegt:
            log.info("notizen.abgelegt", anzahl=len(abgelegt))
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("notizen.nicht_gemeldet", fehler=repr(exc)[:200])


def erledigt_vormerken(hintergrund: BackgroundTasks, me: Me, aufgabe_id: str) -> None:
    """Im Hintergrund und fail-soft wie das Abraeumen: das Abhaken haengt nicht an den Notizen."""
    hintergrund.add_task(_erledigt_melden, me, aufgabe_id)
