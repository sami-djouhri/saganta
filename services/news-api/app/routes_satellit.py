"""`/api/satellit/*`: das Briefing fuer den Lautsprecher (Home Assistant).

Plan N4 (28.11.): Saganta News baut das Briefing, HA spielt das des Owner-Kontos
Abschnitt fuer Abschnitt. HA laeuft im host-mode und kommt ueber
`127.0.0.1:8154` herein.

Nur vom Wirt. `news-api.home.arpa` fuehrt ueber den Reverse Proxy direkt
hierher, und der kommt aus den Docker-Netzen: eine Schranke „Docker-Netze
erlaubt" liesse damit jeden im LAN durch. Zugelassen sind Loopback und die
Bridge-Gateways (`x.x.x.1` im Wirtsnetz), ueber die ein Aufruf an den
veroeffentlichten Port ankommt. Gemessen wird der TCP-Peer, nie ein Header.
Die Antworten tragen Termine und Aufstehzeit.
"""
from __future__ import annotations

import ipaddress
from datetime import date, datetime
from zoneinfo import ZoneInfo

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .briefing_models import UserBriefing
from .config import settings
from .db import get_db
from .services import abschnitte, briefing_service

log = structlog.get_logger()
BERLIN = ZoneInfo("Europe/Berlin")


def vom_wirt(peer: str) -> bool:
    try:
        ip = ipaddress.ip_address(peer)
    except ValueError:
        return False
    if ip.is_loopback:
        return True
    netz = ipaddress.ip_network(settings.satellit_wirt_netz, strict=False)
    return ip.version == 4 and ip in netz and ip.packed[-1] == 1


def nur_vom_wirt(request: Request) -> None:
    peer = request.client.host if request.client else ""
    if not vom_wirt(peer):
        log.warning("satellit.abgewiesen", peer=peer, pfad=request.url.path)
        raise HTTPException(403, "Nur vom Wirt")


router = APIRouter(dependencies=[Depends(nur_vom_wirt)])


class Gehoert(BaseModel):
    datum: date
    nr: int


class Abwesend(BaseModel):
    datum: date


def _sub(db: Session) -> str:
    sub = briefing_service.satellit_sub(db)
    if not sub:
        raise HTTPException(503, "Kein Konto fuer den Lautsprecher")
    return sub


def _heute(db: Session, sub: str, tag: date) -> UserBriefing | None:
    return (db.query(UserBriefing)
            .filter(UserBriefing.sub == sub, UserBriefing.briefing_date == tag).one_or_none())


def ausgabe(ub: UserBriefing | None) -> dict:
    """Was HA liest. `start` ist der Zeitpunkt fuer den Zeit-Trigger."""
    if ub is None:
        return {"datum": None, "start": None, "bereit": False, "abschnitte": []}
    inhalt = ub.content or {}
    sat = inhalt.get("satellit") or {}
    stempel = (inhalt.get("audio_fertig_um") or "")[:19].replace(":", "").replace("-", "")
    out = []
    for a in inhalt.get("abschnitte") or []:
        url = None
        if a.get("dauer_s"):
            url = (f"{settings.satellit_audio_basis}/api/satellit/audio/"
                   f"{ub.briefing_date.isoformat()}/{a['nr']}.wav?v={stempel}")
        out.append({k: a.get(k) for k in ("nr", "art", "gruppe", "titel", "text", "herkunft",
                                           "dauer_s", "gehoert_am")} | {"audio_url": url})
    return {
        "datum": ub.briefing_date.isoformat(),
        "start": sat.get("start"),
        "start_quelle": sat.get("start_quelle"),
        "bereit": any(a["audio_url"] for a in out),
        "dauer_s": round(sum(a.get("dauer_s") or 0 for a in out), 1),
        "push": inhalt.get("push"),
        "abschnitte": out,
        "statistik": inhalt.get("abschnitte_statistik") or {},
    }


@router.get("/heute")
def heute(db: Session = Depends(get_db)) -> dict:
    sub = _sub(db)
    return ausgabe(_heute(db, sub, datetime.now(BERLIN).date()))


@router.get("/audio/{datum}/{nr}.wav")
def audio(datum: date, nr: int, db: Session = Depends(get_db)) -> FileResponse:
    pfad = abschnitte.audio_pfad(_sub(db), datum, nr)
    if not pfad.is_file():
        raise HTTPException(404, "Kein Ton")
    return FileResponse(pfad, media_type="audio/wav")


@router.post("/gehoert")
def gehoert(body: Gehoert, db: Session = Depends(get_db)) -> dict:
    if not briefing_service.gehoert(db, _sub(db), body.datum, body.nr):
        raise HTTPException(404, "Abschnitt unbekannt")
    return {"ok": True}


@router.post("/abwesend")
def abwesend(body: Abwesend, db: Session = Depends(get_db)) -> dict:
    """HA zur Startzeit, wenn niemand zuhause ist: Push statt Lautsprecher."""
    return {"ok": True, "gesendet": briefing_service.push_senden(db, _sub(db), body.datum, "abwesend")}
