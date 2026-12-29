"""``POST /api/assistent``: ein Eingang fuer alle Apps.

Vertrag wie im Kalender (``kalender-bff/ASSISTENT_VERTRAG.md``): die App
schickt Nachricht und Verlauf bis zum Schliessen, zurueck kommen ein Satz,
Vorschlagskarten und die verworfenen Wuensche mit Grund. Dieser Weg
speichert und schreibt nichts.

Geschrieben wird nur ueber ``POST /api/aktion`` (Tipp auf eine Karte) und den
Sprach-Eingang ``POST /api/eingang``, beide im Namen des Aufrufers
(``aktionen.py``).

Welche App gemeint ist, sagt das Feld ``app``; jede bringt ihr Werkzeug mit
(``werkzeuge/<app>.py``). Der Kalender laeuft bis zu seinem Umzug weiter ueber
den kalender-bff.
"""
from __future__ import annotations

from datetime import date as _date
from datetime import datetime
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException
from prometheus_client import Counter
from pydantic import BaseModel, Field

from . import aktionen, eingang, modell
from .auth import AktuellerNutzer, Me, token_fuer
from .config import settings
from .werkzeuge import mealprep, projekte

router = APIRouter()

WARTEZEIT_S = 30.0


class Zeile(BaseModel):
    rolle: str = Field(..., pattern=r"^(nutzer|assistent)$")
    text: str = Field(..., max_length=2000)


class AssistentIn(BaseModel):
    nachricht: str = Field(..., min_length=1, max_length=1000)
    #: Verlauf nur bis zum Schliessen des Blatts, gekappt gegen ein volles Fenster.
    verlauf: list[Zeile] = Field(default_factory=list, max_length=20)
    app: str = Field(..., pattern=r"^(mealprep|projectdeck)$")


def holer(me: Me, basis: str, zielgruppe: str, fehler: type[Exception] = mealprep.AbrufFehler):
    """GET an eine App im Namen des Aufrufers, mit frisch gestempeltem Token."""

    async def holen(pfad: str, **kw: Any) -> Any:
        try:
            async with httpx.AsyncClient(base_url=basis, timeout=WARTEZEIT_S) as klient:
                r = await klient.get(pfad, headers={"Authorization": f"Bearer {token_fuer(me, zielgruppe)}"}, **kw)
        except httpx.HTTPError as e:
            raise fehler(f"nicht erreichbar ({type(e).__name__})") from e
        if r.status_code >= 400:
            raise fehler(f"HTTP {r.status_code}")
        return r.json() if r.content else None

    return holen


#: Ziel des Schreibwegs -> (Adresse, Zielgruppe des Tokens).
def _ziele() -> dict[str, tuple[str, str]]:
    return {
        "einkaufsliste": (settings.einkaufsliste_url, "einkaufsliste-api"),
        "aufgaben": (settings.aufgaben_url, "aufgaben-api"),
        "notizen": (settings.notizen_url, "notizen-api"),
        "projectdeck": (settings.projectdeck_url, "projectdeck-api"),
    }


def rufer(me: Me) -> aktionen.Rufen:
    """Schreibender Aufruf an eine Ziel-App, im Namen des Aufrufers."""

    async def rufen(ziel: str, methode: str, pfad: str, rumpf: Any) -> Any:
        basis, zielgruppe = _ziele()[ziel]
        try:
            async with httpx.AsyncClient(base_url=basis, timeout=WARTEZEIT_S) as klient:
                r = await klient.request(methode, pfad, json=rumpf,
                                         headers={"Authorization": f"Bearer {token_fuer(me, zielgruppe)}"})
        except httpx.HTTPError as e:
            raise aktionen.AbrufFehler(f"{ziel} nicht erreichbar ({type(e).__name__})") from e
        if r.status_code == 404 and methode == "DELETE":
            return None  # schon weg: Zuruecknehmen ist erledigt
        if r.status_code >= 400:
            raise aktionen.AbrufFehler(f"{ziel}: HTTP {r.status_code}")
        return r.json() if r.content else None

    return rufen


@router.post("/api/assistent")
async def assistent(data: AssistentIn, me: Me = AktuellerNutzer) -> dict:
    name = modell.modell()
    verlauf = [(z.rolle, z.text) for z in data.verlauf]
    frueher = [z.text for z in data.verlauf if z.rolle == "nutzer"]

    if data.app == "projectdeck":
        async def frage_p(kontext: str) -> dict:
            return await modell.fragen(name, projekte.SYSTEM, projekte.SCHEMA, "projekt_aktionen",
                                       verlauf, kontext, data.nachricht)

        holen_p = holer(me, settings.projectdeck_url, projekte.ZIELGRUPPE, projekte.AbrufFehler)
        try:
            ergebnis = await projekte.beantworten(holen_p, _date.today(), data.nachricht, frage_p,
                                                  frueher=frueher)
        except projekte.AbrufFehler as e:
            raise HTTPException(502, f"ProjectDeck: {e}") from e
        return {**ergebnis, "modell": name}

    async def frage(kontext: str) -> dict:
        return await modell.fragen(name, mealprep.SYSTEM, mealprep.SCHEMA, "mealprep_aktionen",
                                   verlauf, kontext, data.nachricht)

    holen = holer(me, settings.mealprep_url, mealprep.ZIELGRUPPE)
    try:
        ergebnis = await mealprep.beantworten(
            holen, _date.today(), datetime.now().strftime("%H:%M"), data.nachricht, frage,
            frueher=frueher,
        )
    except mealprep.AbrufFehler as e:
        raise HTTPException(502, f"MealPrep: {e}") from e
    return {**ergebnis, "modell": name}


# ── Schreibweg und Sprach-Eingang ────────────────────────────────────────

class EingangIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000)
    #: Von der App vergeben, damit ein wiederholter Aufruf nichts doppelt anlegt.
    #: Hoechstens 40: die Nachfrage haengt ``-<n>`` je Ziel an (Aktion nimmt 48).
    schluessel: str = Field(..., min_length=8, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")


_FRAGE_TEXT = {"einkauf": "Auf die Einkaufsliste", "aufgabe": "Als Aufgabe", "notiz": "Als Notiz"}

#: Wie gut trifft der Sprach-Eingang? Nur Ergebnis und Ziel, nie der Text.
#: Entscheidet, ob sich Parakeet daheim lohnt (Aufgabe 2ad1593a): oft
#: ``nachfrage`` oder ``nichts`` heisst, die Erkennung liefert schlechte Saetze.
EINGANG = Counter("saganta_eingang_total", "Gesprochene Saetze am Sprach-Eingang",
                  ["ergebnis", "ziel"])
for _ergebnis, _ziele in (("geschrieben", _FRAGE_TEXT), ("fehler", _FRAGE_TEXT),
                          ("nachfrage", ("-",)), ("nichts", ("-",))):
    for _ziel in _ziele:
        EINGANG.labels(_ergebnis, _ziel)  # ab Start mit 0 da, sonst fehlt die Reihe bis zum ersten Satz


@router.post("/api/eingang")
async def sprach_eingang(data: EingangIn, me: Me = AktuellerNutzer) -> dict:
    """Ein gesprochener Satz: klar -> sofort geschrieben, undeutlich -> Nachfrage.

    Kein Modell, nur Regeln (``eingang.py``). Antwort immer mit ``satz`` zum
    Vorlesen oder Anzeigen; ``rueckgaengig`` geht unverändert an
    ``POST /api/aktion/rueckgaengig``.
    """
    e = eingang.einordnen(data.text, _date.today())
    if e.art is None:
        if not e.eintraege:
            EINGANG.labels("nichts", "-").inc()
            return {"geschrieben": False, "satz": "Ich habe nichts verstanden.", "karten": []}
        text = e.eintraege[0]
        optionen = []
        for i, art in enumerate(e.vorschlag):
            eintraege = eingang.einkauf_teilen(text) if art == "einkauf" else [text[:1].upper() + text[1:]]
            optionen.append({"text": _FRAGE_TEXT[art], "daten": {"aktion": {
                "aktion": art, "eintraege": eintraege or [text], "schluessel": f"{data.schluessel}-{i}"}}})
        EINGANG.labels("nachfrage", "-").inc()
        return {"geschrieben": False, "satz": "Wohin damit?",
                "karten": [{"id": "k1", "art": "eingang", "text": text, "optionen": optionen, "hinweis": None}]}
    a = aktionen.Aktion(aktion=e.art, eintraege=e.eintraege, tag=e.tag, faellig=e.faellig,
                        schluessel=data.schluessel)
    try:
        ergebnis = await aktionen.ausfuehren(a, rufer(me))
    except aktionen.AbrufFehler as fehler:
        EINGANG.labels("fehler", e.art).inc()
        raise HTTPException(502, str(fehler)[:300]) from fehler
    EINGANG.labels("geschrieben", e.art).inc()
    return {"geschrieben": True, **ergebnis, "karten": []}


@router.post("/api/aktion")
async def aktion(data: aktionen.Aktion, me: Me = AktuellerNutzer) -> dict:
    """Führt eine Karte aus (Chat oder Nachfrage des Sprach-Eingangs)."""
    try:
        return await aktionen.ausfuehren(data, rufer(me))
    except aktionen.AbrufFehler as fehler:
        raise HTTPException(502, str(fehler)[:300]) from fehler


@router.post("/api/aktion/rueckgaengig")
async def aktion_rueckgaengig(data: aktionen.Rueckgaengig, me: Me = AktuellerNutzer) -> dict:
    try:
        return await aktionen.zuruecknehmen(data, rufer(me))
    except ValueError as fehler:
        raise HTTPException(422, str(fehler)) from fehler
    except aktionen.AbrufFehler as fehler:
        raise HTTPException(502, str(fehler)[:300]) from fehler
