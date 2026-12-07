"""Papierkorb der Termine (seit 2026-11-21), durchgereicht an den nativen Kalender.

Die Engine legt beim Loeschen ab (ganzer Termin, „nur dieser", „diese und
folgende") und holt mit derselben Kennung zurueck; hier steht nur der Weg fuer
Web und App. Der Mandant reist wie bei allen Routen ueber den signierten Kopf.
"""

from fastapi import APIRouter

from .auth import CurrentUser, Me
from .upstream import upstream

router = APIRouter()


@router.get("/api/papierkorb")
async def papierkorb(me: Me = CurrentUser) -> list:
    r = await upstream("GET", "/api/papierkorb")
    return r.json() if r.content else []


@router.post("/api/papierkorb/{eintrag_id}/wiederherstellen")
async def wiederherstellen(eintrag_id: int, me: Me = CurrentUser) -> dict:
    r = await upstream("POST", f"/api/papierkorb/{eintrag_id}/wiederherstellen")
    return r.json() if r.content else {}


@router.delete("/api/papierkorb/{eintrag_id}", status_code=204)
async def endgueltig(eintrag_id: int, me: Me = CurrentUser) -> None:
    await upstream("DELETE", f"/api/papierkorb/{eintrag_id}")
