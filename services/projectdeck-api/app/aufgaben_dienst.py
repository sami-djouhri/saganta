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

import re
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
        wiedervorlage=bool(aufgabe.get("wartet") and (aufgabe.get("wartet_bis") or aufgabe.get("wartet_auf_id"))),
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
    # Unter einem Schluessel, den kein Slug tragen kann (Slugs haben kein Leerzeichen).
    je[OFFENE_KENNUNGEN] = {str(a.get("id", ""))[:8] for a in alle if not a.get("erledigt")}
    return je


#: Schluessel in ``offene_je_projekt`` fuer die Kennungen aller offenen Aufgaben.
OFFENE_KENNUNGEN = " kennungen"

_RANG = {"hoch": 0, "mittel": 1, "niedrig": 2}


def naechste_aufgabe_aus(aufgaben: list[dict], gewaehlt: dict[str, str | None] | None = None) -> dict[str, dict]:
    """Slug -> die wichtigste offene Aufgabe, wartende nur ersatzweise.

    Reihenfolge: Prioritaet, dann die frueheste Frist, dann der Titel (stabil).
    Nur das Zuhause zaehlt, nicht ``weitere_projekte``: sonst zeigte ein
    Projekt als naechsten Schritt eine Aufgabe, die woanders bearbeitet wird.
    Entscheid 05.12.: die naechste Aktion entsteht aus den Aufgaben, ein
    Freitext im Projekt geht nur vor, wenn er gesetzt ist; von Hand gepflegt
    veraltete sie laufend.

    ``gewaehlt`` (Slug -> Kennung, Feld ``naechste_aufgabe_id``, 25.12.)
    geht allem vor, aber nur, solange die Aufgabe offen ist und nicht wartet.
    So faellt die Wahl von selbst weg, ohne dass jemand sie loeschen muss:
    vorher entschied bei gleicher Prioritaet und ohne Frist das Alphabet.

    Wartet alles, zaehlt die Aufgabe mit der fruehesten Wiedervorlage
    (25.12.): vorher stand an solchen Projekten nichts, und der Stand wurde als
    Freitext von Hand nachgetragen, der dann stehen blieb.
    """
    beste: dict[str, tuple] = {}
    for a in aufgaben:
        slug = a.get("projekt")
        if not slug or a.get("erledigt") or not a.get("titel"):
            continue
        wartet = bool(a.get("wartet"))
        ist_wahl = bool(gewaehlt) and not wartet and _gleiche_kennung(gewaehlt.get(slug), a.get("id"))
        schluessel = (not ist_wahl, wartet, (a.get("wartet_bis") or "9999-12-31") if wartet else "",
                      _RANG.get(a.get("prioritaet") or "mittel", 1), a.get("faellig") or "9999-12-31",
                      a["titel"])
        if slug not in beste or schluessel < beste[slug][0]:
            beste[slug] = (schluessel, a)
    return {slug: a for slug, (_, a) in beste.items()}


def _gleiche_kennung(wahl: str | None, kennung) -> bool:
    """Volle Kennung oder ihr Anfang (mindestens 8 Zeichen, wie in Freitexten)."""
    return bool(wahl) and len(wahl) >= 8 and str(kennung or "").startswith(wahl)


def anzeige_je_projekt(aufgaben: list[dict], gewaehlt: dict[str, str | None] | None = None) -> dict[str, dict]:
    """Slug -> ``naechste_aufgabe`` (Text) und ``naechste_gewaehlt`` fuer ``ProjectOut``."""
    return {slug: {"naechste_aufgabe": schritt_text(a),
                   "naechste_gewaehlt": bool(gewaehlt) and not a.get("wartet")
                   and _gleiche_kennung(gewaehlt.get(slug), a.get("id"))}
            for slug, a in naechste_aufgabe_aus(aufgaben, gewaehlt).items()}


def schritt_text(aufgabe: dict, heute: date | None = None) -> str:
    """Der Titel; an einer wartenden Aufgabe steht davor, bis wann sie wartet."""
    if not aufgabe.get("wartet"):
        return aufgabe["titel"]
    tag = _datum((aufgabe.get("wartet_bis") or "")[:10] or None)
    if not tag:
        return f"Wartet: {aufgabe['titel']}"
    jahr = "" if tag.year == (heute or date.today()).year else str(tag.year)
    return f"Wartet bis {tag:%d.%m.}{jahr}: {aufgabe['titel']}"


def naechste_aus(aufgaben: list[dict]) -> dict[str, str]:
    """Slug -> Text des naechsten Schritts, siehe ``naechste_aufgabe_aus``."""
    return {slug: schritt_text(a) for slug, a in naechste_aufgabe_aus(aufgaben).items()}


#: Kennung einer Aufgabe, wie sie in Freitexten genannt wird (erste 8 Zeichen).
_KENNUNG = re.compile(r"(?<![0-9a-f-])[0-9a-f]{8}(?![0-9a-f])")


def erledigte_kennungen(text: str | None, offene: set[str] | None) -> list[str]:
    """Kennungen im Freitext, wenn KEINE davon mehr offen ist; sonst leer.

    Der Freitext der naechsten Aktion nennt seine Aufgabe ueber die Kennung.
    Ist die Aufgabe erledigt, bleibt der Text stehen und geht der errechneten
    Aufgabe weiter vor (am 25.12. bei vier Projekten so gefunden). ``offene``
    sind die Kennungen aller offenen Aufgaben, auch fremder Projekte; ``None``
    heisst, der Dienst hat nicht geantwortet, dann wird nichts behauptet.
    """
    if not text or offene is None:
        return []
    genannt = _KENNUNG.findall(text)
    if not genannt or any(k in offene for k in genannt):
        return []
    return genannt


def naechste_je_projekt(me: Me, slugs: list[str] | None = None,
                        gewaehlt: dict[str, str | None] | None = None) -> dict[str, dict]:
    """Wie ``anzeige_je_projekt`` am Dienst; ohne Antwort leer (eine Anzeige, kein Urteil)."""
    params = {"projekt": ",".join(slugs)} if slugs else None
    try:
        return anzeige_je_projekt(aufruf(me, "GET", "/api/aufgaben", params=params) or [], gewaehlt)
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
