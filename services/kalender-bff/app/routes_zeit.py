"""Zeit von Hand: Timer und Haken, durchgereicht an den nativen Kalender.

Gegenstueck zu `kalender/backend/routers/zeit.py` (2026-11-01). Ohne diese Routen
erreicht die Android-App den Timer nicht: sie spricht ausschliesslich diesen BFF.

Die Modelle spiegeln die des Dienstes, damit ein Tippfehler hier mit 422 endet
und nicht erst als 422 von dort, verpackt in einen 422-Text.
"""
from datetime import date

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from .auth import CurrentUser, Me
from .upstream import upstream

router = APIRouter()

_BEZUG = r"^(session|event|todo)$"
_BEZUG_TIMER = r"^(session|habit|event|todo)$"


class TimerStart(BaseModel):
    titel: str = Field(..., min_length=1, max_length=300)
    art: str | None = None
    bezug_typ: str | None = Field(default=None, pattern=_BEZUG_TIMER)
    bezug_id: str | None = Field(default=None, max_length=200)
    seit: str | None = None


class TimerStopp(BaseModel):
    ende: str | None = None


class Haken(BaseModel):
    titel: str = Field(..., min_length=1, max_length=300)
    start: str
    ende: str
    art: str | None = None
    bezug_typ: str | None = Field(default=None, pattern=_BEZUG)
    bezug_id: str | None = Field(default=None, max_length=200)


@router.get("/api/zeit/timer")
async def timer(me: Me = CurrentUser) -> dict:
    return (await upstream("GET", "/api/zeit/timer")).json()


@router.post("/api/zeit/timer/start")
async def timer_start(data: TimerStart, me: Me = CurrentUser) -> dict:
    r = await upstream("POST", "/api/zeit/timer/start", json=data.model_dump(exclude_none=True))
    return r.json()


@router.post("/api/zeit/timer/stopp")
async def timer_stopp(data: TimerStopp | None = None, me: Me = CurrentUser) -> dict:
    nutzlast = data.model_dump(exclude_none=True) if data else {}
    return (await upstream("POST", "/api/zeit/timer/stopp", json=nutzlast)).json()


@router.post("/api/zeit/haken", status_code=201)
async def haken(data: Haken, me: Me = CurrentUser) -> dict:
    r = await upstream("POST", "/api/zeit/haken", json=data.model_dump(exclude_none=True))
    return r.json()


class Nachtrag(BaseModel):
    habit_id: str = Field(..., min_length=1, max_length=36)
    start: str
    ende: str
    titel: str | None = Field(default=None, max_length=300)


@router.post("/api/zeit/nachtragen", status_code=201)
async def nachtragen(data: Nachtrag, me: Me = CurrentUser) -> dict:
    """Zeit fuer eine Gewohnheit ohne geplante Sitzung (seit 2026-11-13)."""
    r = await upstream("POST", "/api/zeit/nachtragen", json=data.model_dump(exclude_none=True))
    return r.json()


class Einplanen(BaseModel):
    habit_id: str = Field(..., min_length=1, max_length=36)
    start: str
    ende: str


@router.post("/api/zeit/einplanen", status_code=201)
async def einplanen(data: Einplanen, me: Me = CurrentUser) -> dict:
    """Gewohnheit in eine freie Luecke legen (App „Luecke nutzen“, seit 2026-12-09)."""
    r = await upstream("POST", "/api/zeit/einplanen", json=data.model_dump())
    return r.json()


@router.get("/api/zeit/belege")
async def belege(
    von: date = Query(...),
    bis: date = Query(...),
    me: Me = CurrentUser,
) -> dict:
    r = await upstream("GET", "/api/zeit/belege", params={"von": str(von), "bis": str(bis)})
    return r.json()


@router.get("/api/zeit/statistik")
async def statistik(me: Me = CurrentUser, week: str | None = Query(None, pattern=r"^\d{4}-W\d{2}$")) -> dict:
    """Wohin die Zeit geht: Woche gegen Vorwoche, geplant gegen getan."""
    r = await upstream("GET", "/api/zeit/statistik", params={"week": week} if week else None, timeout=30)
    return r.json()



class HandyEintrag(BaseModel):
    taetigkeit: str = Field(..., min_length=1, max_length=100)
    start: str
    ende: str
    extern_id: str = Field(..., min_length=1, max_length=200)
    art: str | None = Field(default=None, max_length=20)
    titel: str | None = Field(default=None, max_length=300)
    genau: bool = False


class HandyStapel(BaseModel):
    eintraege: list[HandyEintrag] = Field(default_factory=list, max_length=2000)
    # Beides gesetzt: der Stapel ist der ganze Stand dieses Zeitraums (Dienst ersetzt).
    fenster_von: str | None = None
    fenster_bis: str | None = None


@router.post("/api/zeit/handy")
async def handy(data: HandyStapel, me: Me = CurrentUser) -> dict:
    r = await upstream("POST", "/api/zeit/handy", json=data.model_dump(exclude_none=True), timeout=30)
    return r.json()


@router.get("/api/zeit/ist")
async def ist(
    von: date = Query(...),
    bis: date = Query(...),
    me: Me = CurrentUser,
) -> dict:
    """Gemessene Bloecke im Zeitraum, zugeschnitten wie die Bilanz."""
    r = await upstream("GET", "/api/zeit/ist", params={"von": str(von), "bis": str(bis)})
    return r.json()



class Rueckantwort(BaseModel):
    antwort: str = Field(..., pattern=r"^(ja|teils|nein|unklar)$")
    minuten: int | None = Field(default=None, ge=1, le=24 * 60)


@router.get("/api/zeit/rueckfragen")
async def rueckfragen(me: Me = CurrentUser) -> dict:
    r = await upstream("GET", "/api/zeit/rueckfragen", timeout=30)
    return r.json()


@router.post("/api/zeit/rueckfragen/{session_id}")
async def rueckfrage_beantworten(session_id: str, data: Rueckantwort, me: Me = CurrentUser) -> dict:
    r = await upstream("POST", f"/api/zeit/rueckfragen/{session_id}", json=data.model_dump(exclude_none=True))
    return r.json()



class AnwesenheitAntwort(BaseModel):
    art: str = Field(..., pattern=r"^(frueher_schluss|was_ist_heute)$")
    antwort: str = Field(..., pattern=r"^(feierabend|krank|nur_kurz|frei|homeoffice|handy_vergessen)$")
    ankunft: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
    ende: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")


@router.get("/api/zeit/anwesenheit/frage")
async def anwesenheit_frage(me: Me = CurrentUser) -> dict:
    r = await upstream("GET", "/api/zeit/anwesenheit/frage")
    return r.json()


@router.post("/api/zeit/anwesenheit/antwort")
async def anwesenheit_antworten(data: AnwesenheitAntwort, me: Me = CurrentUser) -> dict:
    r = await upstream("POST", "/api/zeit/anwesenheit/antwort", json=data.model_dump(exclude_none=True),
                       timeout=60)
    return r.json()
