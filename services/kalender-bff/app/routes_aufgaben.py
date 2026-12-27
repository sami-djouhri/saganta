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
from pydantic import BaseModel, Field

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


async def dienst(me: Me, methode: str, pfad: str, **kw) -> httpx.Response:
    """Ein Aufruf am Aufgaben-Dienst im Namen des geprueften Aufrufers.

    503, wenn der Dienst nicht antwortet oder selbst scheitert; 4xx reicht der
    Aufrufer durch oder wertet es aus (die Antwort kommt zurueck, nicht geworfen).
    """
    try:
        async with httpx.AsyncClient(
            base_url=settings.aufgaben_api_url, timeout=kw.pop("timeout", settings.aufgaben_timeout_seconds)
        ) as klient:
            r = await klient.request(methode, pfad, headers={"Authorization": f"Bearer {_token(me)}"}, **kw)
    except httpx.HTTPError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Aufgaben-Dienst nicht erreichbar") from exc
    if r.status_code >= 500:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"Aufgaben-Dienst {r.status_code}")
    return r


def als_todo(a: dict) -> dict:
    """Eine Aufgabe des Dienstes in der Todo-Form, die Kalender-Web und -App lesen."""
    return {
        "id": a.get("id"), "title": a.get("titel"), "description": a.get("notiz"),
        "priority": a.get("prioritaet") or "mittel", "due_date": a.get("faellig"),
        "due_time": None, "completed": bool(a.get("erledigt")), "completed_at": a.get("erledigt_am"),
        "recurrence": None, "project_id": None, "goal_id": None,
        "status": "done" if a.get("erledigt") else "open", "scheduling_mode": "pool",
        "estimated_minutes": a.get("dauer_min"), "scheduled_start": a.get("start"),
        "scheduled_end": a.get("ende"), "planned_date": a.get("tag"),
    }


#: So viele offene Aufgaben kennt der Chat hoechstens (fuer den Namensabgleich
#: der Regeln; das Modell sieht davon nur die dringendsten, `KONTEXT_AUFGABEN`).
CHAT_AUFGABEN_MAX = 150


def aufgaben_fuer_chat(roh: list, heute_iso: str, grenze_iso: str) -> list[dict]:
    """Die offenen Aufgaben, um die es im Kalender-Chat gehen kann, dringendste zuerst.

    Eigene Aufgaben alle. Projektaufgaben nur, wenn sie an einen Tag geheftet
    sind oder bis ``grenze_iso`` faellig werden: sonst steht der ganze
    Entwicklungsvorrat im Chat, und „Steuer“ trifft irgendeine Projektkarte
    (derselbe Schnitt wie beim Tagesplaner des Dienstes).
    """
    gewaehlt = []
    for a in roh:
        if not isinstance(a, dict) or a.get("erledigt") or not a.get("id") or not a.get("titel"):
            continue
        frist = str(a.get("faellig") or "")[:10]
        if a.get("projekt") and not a.get("tag") and not (frist and frist <= grenze_iso):
            continue
        gewaehlt.append(a)
    gewaehlt.sort(key=lambda a: (str(a.get("faellig") or "9999")[:10], str(a.get("erstellt_am") or "")))
    return [als_todo(a) for a in gewaehlt[:CHAT_AUFGABEN_MAX]]


async def offene_fuer_chat(me: Me, heute_iso: str, grenze_iso: str) -> list[dict] | None:
    """Wie ``aufgaben_fuer_chat``, aus dem Dienst. None, wenn er nicht antwortet
    (der Chat arbeitet dann ohne Aufgaben weiter und sagt es nicht falsch)."""
    try:
        r = await dienst(me, "GET", "/api/aufgaben")
    except HTTPException:
        return None
    if r.status_code != 200:
        return None
    daten = r.json()
    return aufgaben_fuer_chat(daten if isinstance(daten, list) else [], heute_iso, grenze_iso)


async def plan_fuer_tag(me: Me, tag: str) -> dict:
    """Vorschau des Tagesplaners im Aufgaben-Dienst (``festlegen: false``, aendert nichts).

    Der Dienst waehlt die Kandidaten (Vorrat, an den Tag geheftet, faellig) und
    fragt selbst den Planer des Kalenders nach freier Zeit.
    """
    r = await dienst(me, "POST", "/api/planen", json={"datum": tag, "festlegen": False}, timeout=30.0)
    if r.status_code >= 400:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Aufgaben-Dienst lehnte ab: {r.status_code}")
    daten = r.json()
    return daten if isinstance(daten, dict) else {}


async def abhaken(me: Me, aufgabe_id: str, offen: bool = False) -> dict | None:
    """Abhaken (oder wieder oeffnen) im Aufgaben-Dienst. None, wenn er die Kennung nicht kennt."""
    r = await dienst(me, "POST", f"/api/aufgaben/{aufgabe_id}/{'offen' if offen else 'erledigt'}")
    if r.status_code == 404:
        return None
    if r.status_code >= 400:
        raise HTTPException(r.status_code, r.text[:200])
    return als_todo(r.json())


_ZEITPUNKT = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$"


class EinplanenIn(BaseModel):
    """Zeit einer Aufgabe, Berliner Wanduhr ohne Zone (so rechnet der Dienst)."""
    start: str = Field(..., pattern=_ZEITPUNKT)
    ende: str = Field(..., pattern=_ZEITPUNKT)


@router.post("/api/aufgaben/{aufgabe_id}/einplanen")
async def einplanen(aufgabe_id: str, data: EinplanenIn, me: Me = CurrentUser) -> dict:
    """Gibt einer Aufgabe Tag und Uhrzeit (Karte ``aufgabe_einplanen`` des Chats).

    Festgehalten wird beim Aufgaben-Dienst; der meldet die Belegung an den
    Kalender, dort steht sie danach im Tag. Kein Termin, keine zweite Kopie.
    """
    if data.ende <= data.start or data.ende[:10] != data.start[:10]:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Ende muss am selben Tag nach dem Beginn liegen")
    r = await dienst(me, "PUT", f"/api/aufgaben/{aufgabe_id}",
                     json={"tag": data.start[:10], "start": data.start, "ende": data.ende})
    if r.status_code >= 400:
        raise HTTPException(r.status_code, r.text[:200])
    return als_todo(r.json())
