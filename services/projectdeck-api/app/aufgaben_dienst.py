"""Der Weg zum Aufgaben-Dienst, im Namen des Aufrufers.

Seit der sechsten Fragerunde (04.11., `docs/RICHTUNG.md`) gehoeren Aufgaben
`aufgaben-api`. Das ProjectDeck zeigt die Aufgaben eines Projekts, legt an und
hakt ab, **ohne eigene Kopie**. Eine Aufgabe nennt ihr Projekt ueber dessen
Slug (wie die Notizen); der Slug ist nach dem Anlegen nicht aenderbar.

Das Token stempelt dieser Dienst selbst, mit `aud=aufgaben-api` und dem
`sub` des Aufrufers, 60 Sekunden gueltig, dasselbe Muster wie
`aufgaben-api/app/kalender.py`. Der `sub` kommt ausschliesslich aus dem schon
geprueften Token der Anfrage.
"""
from __future__ import annotations

import threading
import time
from datetime import date
from types import SimpleNamespace
from typing import Any

import httpx
from jose import jwt

from .auth import Me
from .config import settings

ZIELGRUPPE = "aufgaben-api"


class AufgabenNichtErreichbar(Exception):
    """Netz, Zeitueberschreitung oder 5xx."""


def _token(me: Me) -> str:
    jetzt = int(time.time())
    return jwt.encode(
        {"iss": "saganta", "sub": me.sub, "email": me.email, "aud": ZIELGRUPPE,
         "iat": jetzt, "exp": jetzt + 60},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


_klient: httpx.Client | None = None
_klient_sperre = threading.Lock()


def _gemeinsamer_klient() -> httpx.Client:
    """Ein Client fuer den ganzen Prozess, erst beim ersten Aufruf gebaut.

    Bis 2026-12-12 entstand je Aufruf ein eigener Client, und jeder baute
    einen SSL-Kontext mit der ganzen CA-Liste (auch fuer http://). Unter Last
    (Werkzeuge fragen alle Projekte nacheinander ab, gemessen bis 4400 Aufrufe
    pro Stunde) wuchs der Prozess so ueber die Threads des Threadpools
    zerstueckelt bis an mem_limit (Alarm ContainerMemoryGrowing). Nachgestellt
    mit 6000 Aufrufen im Image: 88 -> 191 MB je Aufruf ein Client, 90 -> 123 MB
    mit einem gemeinsamen. httpx.Client ist fuer parallele Aufrufe aus
    mehreren Threads gedacht (ein Verbindungspool).
    """
    global _klient
    if _klient is None:
        with _klient_sperre:
            if _klient is None:
                _klient = httpx.Client(base_url=settings.aufgaben_api_url,
                                       timeout=settings.aufgaben_timeout_seconds)
    return _klient


def aufruf(me: Me, methode: str, pfad: str, **kw: Any) -> Any:
    """Ein Aufruf am Aufgaben-Dienst. Wirft bei 4xx ``httpx.HTTPStatusError``."""
    try:
        antwort = _gemeinsamer_klient().request(
            methode, pfad, headers={"Authorization": f"Bearer {_token(me)}"}, **kw)
    except httpx.HTTPError as exc:
        raise AufgabenNichtErreichbar(str(exc)) from exc
    if antwort.status_code >= 500:
        raise AufgabenNichtErreichbar(f"aufgaben-api {antwort.status_code}")
    antwort.raise_for_status()
    return antwort.json() if antwort.content else None


def _datum(wert: str | None) -> date | None:
    return date.fromisoformat(wert) if wert else None


def als_task(aufgabe: dict) -> SimpleNamespace:
    """Eine Aufgabe des Dienstes in der Form, die Risiko und Befunde lesen.

    Nur die Felder, die `deadline_risk` und `rules` anfassen. Planbar ist,
    was nicht wartet: der Planer des Dienstes ueberspringt Wartende auch.
    """
    return SimpleNamespace(
        status="done" if aufgabe.get("erledigt") else "open",
        can_schedule=not aufgabe.get("wartet"),
        remaining_minutes=None,
        estimated_minutes=aufgabe.get("dauer_min"),
        deadline=_datum(aufgabe.get("faellig")),
    )


def offene_je_projekt(me: Me) -> dict[str, list[SimpleNamespace]] | None:
    """Offene Aufgaben nach Projekt-Slug, ``None`` wenn der Dienst nicht antwortet.

    ``None`` und ``{}`` sind zwei Antworten: „weiss nicht" und „keine".
    Wer beide gleich behandelt, meldet bei einem Ausfall fuer jedes Projekt mit
    Frist „kein planbarer Task" (fail-soft heisst hier: nichts behaupten).
    """
    try:
        alle = aufruf(me, "GET", "/api/aufgaben") or []
    except (AufgabenNichtErreichbar, httpx.HTTPStatusError):
        return None
    je: dict[str, list[SimpleNamespace]] = {}
    for a in alle:
        if a.get("projekt"):
            je.setdefault(a["projekt"], []).append(als_task(a))
    return je


_RANG = {"hoch": 0, "mittel": 1, "niedrig": 2}


def naechste_aus(aufgaben: list[dict]) -> dict[str, str]:
    """Slug -> Titel der wichtigsten offenen, nicht wartenden Aufgabe.

    Reihenfolge: Prioritaet, dann die frueheste Frist, dann der Titel (stabil).
    Nur das Zuhause zaehlt, nicht ``weitere_projekte``: sonst zeigte ein
    Projekt als naechsten Schritt eine Aufgabe, die woanders bearbeitet wird.
    Entscheid 05.12.: die naechste Aktion entsteht aus den Aufgaben, ein
    Freitext im Projekt geht nur vor, wenn er gesetzt ist; von Hand gepflegt
    veraltete sie laufend.
    """
    beste: dict[str, tuple] = {}
    for a in aufgaben:
        slug = a.get("projekt")
        if not slug or a.get("erledigt") or a.get("wartet"):
            continue
        schluessel = (_RANG.get(a.get("prioritaet") or "mittel", 1), a.get("faellig") or "9999-12-31",
                      a.get("titel") or "")
        if slug not in beste or schluessel < beste[slug][0]:
            beste[slug] = (schluessel, a.get("titel"))
    return {slug: titel for slug, (_, titel) in beste.items() if titel}


def naechste_je_projekt(me: Me, slugs: list[str] | None = None) -> dict[str, str]:
    """Wie ``naechste_aus`` am Dienst; ohne Antwort leer (eine Anzeige, kein Urteil)."""
    params = {"projekt": ",".join(slugs)} if slugs else None
    try:
        return naechste_aus(aufruf(me, "GET", "/api/aufgaben", params=params) or [])
    except (AufgabenNichtErreichbar, httpx.HTTPStatusError):
        return {}


def zaehlung(me: Me) -> dict[str, dict[str, int]] | None:
    try:
        return aufruf(me, "GET", "/api/projekte/zaehlung") or {}
    except (AufgabenNichtErreichbar, httpx.HTTPStatusError):
        return None


def zaehlung_gruppen(me: Me, gruppen: dict[str, list[str]]) -> dict[str, dict[str, int]] | None:
    """Stand je Gruppe von Slugs, jede Aufgabe einmal je Gruppe.

    Fuer Summen ueber einen Teilbaum. Die Summe ueber ``zaehlung()`` je Slug
    zaehlte eine Aufgabe, die in Eltern und Kind haengt, doppelt.
    """
    if not gruppen:
        return {}
    try:
        return aufruf(me, "POST", "/api/projekte/zaehlung/gruppen", json=gruppen) or {}
    except (AufgabenNichtErreichbar, httpx.HTTPStatusError):
        return None


# --- Was Risiko, Befunde und KI-Begruendung lesen --------------------------
#
# Beide liefern ``(aufgaben, unbekannt)``. ``project_tasks`` liest seit dem
# Umzug niemand mehr; die Tabelle bleibt als Archiv stehen.


def quelle_alle(me: Me) -> tuple[dict[str, list[SimpleNamespace]], bool]:
    je = offene_je_projekt(me)
    return (je or {}), je is None


def quelle_projekt(me: Me, slug: str) -> tuple[list[SimpleNamespace], bool]:
    try:
        roh = aufruf(me, "GET", "/api/aufgaben", params={"projekt": slug}) or []
    except (AufgabenNichtErreichbar, httpx.HTTPStatusError):
        return [], True
    return [als_task(a) for a in roh], False
