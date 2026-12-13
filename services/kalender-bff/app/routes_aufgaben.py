"""Was im Aufgaben-Dienst geplant ist, fuer die Kalenderansicht (seit 2026-11-11).

Die Aufgaben gehoeren `aufgaben-api` (seit 2026-11-03). Der Kalender zeigte
sie danach nirgends mehr: Web und App lasen weiter `/api/todos` des nativen
Kalenders, und diese Tabelle ist seit dem Umzug leer. Eine eingeplante Aufgabe
stand also in der Aufgaben-App mit Uhrzeit und im Kalender nicht.

Bearbeitet wird eine Aufgabe in der Aufgaben-App; der Kalender haelt keine
Kopie. Angelegt wird sie aber auch aus dem Kalender heraus (Schnellerfassung
„als Aufgabe merken“, „Aufgabe anlegen“ in der App): ``aufgabe_anlegen`` ist
der eine Schreibweg dafuer (seit 2026-12-12). Bis dahin gingen beide Wege an
die leere Todo-Tabelle des Kalenders, und die Aufgabe tauchte in der
Aufgaben-App nie auf.

Das Token stempelt der BFF selbst, mit `aud=aufgaben-api` und dem `sub`
des schon geprueften Aufrufers, 60 Sekunden gueltig (Muster
`projectdeck-api/app/aufgaben_dienst.py`). Der `sub` kommt nie aus einem
Parameter.
"""
import time
from datetime import datetime, timedelta

import httpx
from fastapi import APIRouter, HTTPException, Query, status
from jose import jwt

from .auth import CurrentUser, Me
from .config import settings

router = APIRouter()

ZIELGRUPPE = "aufgaben-api"
_DATE = r"^\d{4}-\d{2}-\d{2}$"


def _token(me: Me) -> str:
    jetzt = int(time.time())
    return jwt.encode(
        {"iss": "saganta", "sub": me.sub, "email": me.email, "aud": ZIELGRUPPE,
         "iat": jetzt, "exp": jetzt + 60},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


@router.get("/api/aufgaben/zeitraum")
async def aufgaben_im_zeitraum(
    me: Me = CurrentUser,
    von: str = Query(..., pattern=_DATE),
    bis: str = Query(..., pattern=_DATE),
) -> list:
    """Offene Aufgaben mit Uhrzeit oder Plantag im Zeitraum, Felder wie im Dienst.

    ⚠️ 503, wenn der Dienst nicht antwortet: die Kalenderansicht zeigt dann ihre
    Termine ohne Aufgaben, statt zu scheitern (fail-soft beim Aufrufer).
    """
    try:
        async with httpx.AsyncClient(
            base_url=settings.aufgaben_api_url, timeout=settings.aufgaben_timeout_seconds
        ) as klient:
            r = await klient.get(
                "/api/aufgaben/zeitraum",
                params={"von": von, "bis": bis},
                headers={"Authorization": f"Bearer {_token(me)}"},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Aufgaben-Dienst nicht erreichbar") from exc
    if r.status_code >= 500:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"Aufgaben-Dienst {r.status_code}")
    if r.status_code >= 400:
        raise HTTPException(r.status_code, r.text[:200])
    return r.json()


def _zeitpunkt(tag: str | None, uhrzeit: str | None) -> str | None:
    """'2026-12-13' + '09:30' -> ISO ohne Zone (der Dienst rechnet Berlin-naiv)."""
    if not tag or not uhrzeit:
        return None
    return datetime.fromisoformat(f"{tag}T{uhrzeit}").isoformat()


def aufgabe_aus_kalender(
    *,
    titel: str,
    tag: str | None = None,
    uhrzeit: str | None = None,
    bis: str | None = None,
    dauer_min: int | None = None,
    notiz: str | None = None,
    prioritaet: str | None = None,
    energie: str | None = None,
) -> dict:
    """Uebersetzt die Kalender-Felder in einen Rumpf fuer ``POST /api/aufgaben``.

    Kalender-Projekte und -Ziele gehen bewusst nicht mit: ihre Kennungen gibt es
    im Aufgaben-Dienst nicht (dort sind Projekte Slugs).
    """
    rumpf: dict = {"titel": titel}
    if notiz:
        rumpf["notiz"] = notiz
    if prioritaet:
        # Der Kalender kennt zusaetzlich „dringend“, der Dienst hoert bei „hoch“ auf.
        rumpf["prioritaet"] = "hoch" if prioritaet == "dringend" else prioritaet
    if energie:
        rumpf["energie"] = {"low": "niedrig", "medium": "mittel", "high": "hoch"}.get(energie, energie)
    if tag:
        rumpf["faellig"] = tag
    if dauer_min:
        rumpf["dauer_min"] = dauer_min
    start = _zeitpunkt(tag, uhrzeit)
    if start:
        rumpf["start"] = start
        rumpf["tag"] = tag
        ende = _zeitpunkt(tag, bis) if bis and bis > uhrzeit else None
        if ende is None and dauer_min:
            ende = (datetime.fromisoformat(start) + timedelta(minutes=dauer_min)).isoformat()
        if ende:
            rumpf["ende"] = ende
    return rumpf


async def aufgabe_anlegen(me: Me, rumpf: dict) -> dict:
    """Legt eine Aufgabe im Aufgaben-Dienst an und gibt dessen Antwort zurueck.

    ⚠️ Anders als der Lese-Weg nicht fail-soft: scheitert der Dienst, bekommt
    der Aufrufer 503 und behaelt die Eingabe (Web: Fehlermeldung, App:
    Warteschlange), statt dass die Aufgabe wortlos verloren geht.
    """
    try:
        async with httpx.AsyncClient(
            base_url=settings.aufgaben_api_url, timeout=settings.aufgaben_timeout_seconds
        ) as klient:
            r = await klient.post(
                "/api/aufgaben", json=rumpf,
                headers={"Authorization": f"Bearer {_token(me)}"},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Aufgaben-Dienst nicht erreichbar") from exc
    if r.status_code >= 500:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"Aufgaben-Dienst {r.status_code}")
    if r.status_code >= 400:
        raise HTTPException(r.status_code, r.text[:200])
    return r.json()
