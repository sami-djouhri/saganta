"""Projektfristen aus dem Projekte-Dienst, im Namen des Aufrufers (seit 2026-12-22).

Wofuer: „Frist vererben“ (Owner-Wahl, Aufgabe 087469db). Eine Projektaufgabe
ohne eigene Frist laeuft im Tagesplan mit, sobald die Frist ihres Projekts
hoechstens ``VORLAUF_TAGE`` entfernt ist, und wird nach dieser Frist sortiert.

Fail-soft: antwortet der Projekte-Dienst nicht, plant der Planer wie vorher
(Projektaufgaben nur geheftet oder mit eigener Frist). Eine fehlende Frist darf
den Tagesplan nie verhindern.

Das Token stempelt dieser Dienst selbst wie beim Kalender (`kalender.py`):
`aud=projectdeck-api`, `sub` nur aus dem schon geprueften Token, 60 Sekunden.
"""
from __future__ import annotations

import logging
from datetime import date

import httpx

from .auth import Me
from .config import settings
from .kalender import stempel

ZIELGRUPPE = "projectdeck-api"
WARTEZEIT_S = 5.0
VORLAUF_TAGE = 14
# Ruhende Projekte vererben nichts: ihre Frist ist kein Grund, heute daran zu arbeiten.
RUHEND = {"frozen", "archived", "shutdown", "shutdown_candidate"}

_log = logging.getLogger("uvicorn.error")


def fristen(me: Me) -> dict[str, date]:
    """Slug -> Frist der laufenden Projekte des Aufrufers; leer, wenn nichts zu holen ist."""
    if not settings.projectdeck_api_url:
        return {}
    try:
        with httpx.Client(base_url=settings.projectdeck_api_url, timeout=WARTEZEIT_S) as klient:
            antwort = klient.get("/api/projects", headers={"Authorization": f"Bearer {stempel(me, ZIELGRUPPE)}"})
        antwort.raise_for_status()
        liste = antwort.json()
    except (httpx.HTTPError, ValueError) as exc:
        _log.warning("Projektfristen nicht abrufbar, plane ohne: %s", exc)
        return {}
    aus: dict[str, date] = {}
    for p in liste if isinstance(liste, list) else []:
        slug, frist = p.get("slug"), p.get("deadline_date")
        if not slug or not frist or p.get("status") in RUHEND:
            continue
        try:
            aus[slug] = date.fromisoformat(frist)
        except (TypeError, ValueError):
            continue
    return aus


def geerbte_frist(projekt: str | None, weitere: list | None, fristen_: dict[str, date]) -> date | None:
    """Die frueheste Frist unter dem Projekt und den angehefteten Projekten."""
    kandidaten = [fristen_[s] for s in [projekt, *(weitere or [])] if s and s in fristen_]
    return min(kandidaten) if kandidaten else None
