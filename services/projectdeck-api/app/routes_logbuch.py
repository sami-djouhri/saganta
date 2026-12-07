"""Logbuch, Zeit und Wochenbudget je Projekt (2026-11-30).

Auftrag: das ProjectDeck soll Projekte verwalten und keine zweite
Aufgaben-App sein. Dazu gehoert, was mit einem Projekt passiert ist (Logbuch)
und wie viel Zeit hineinfliesst, gemessen am Wochenbudget (Zeit).

Beide lesen fremde Bestaende (Aufgaben-Dienst, Kalender) und sagen es, wenn
einer fehlt (``aufgaben_fehlen``, ``termine_fehlen``), statt eine Null zu
zeigen, die wie gemessen aussieht.
"""

from __future__ import annotations

from datetime import date, timedelta

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import aufgaben_dienst, gliederung, nachbarn, zeit
from .auth import CurrentUser, Me
from .db import get_db
from .models import Project, ProjectLogEintrag, ProjectReview
from .routes_akte import _eigenes
from .util import today

router = APIRouter()

#: Felder, deren Aenderung der Dienst selbst ins Logbuch schreibt.
VERMERKTE_FELDER = {
    "status": "status",
    "next_action": "schritt",
    "weekly_time_budget_minutes": "budget",
}


def _text(wert) -> str | None:
    if wert is None or wert == "":
        return None
    return str(wert)[:500]


def vorher(p: Project) -> dict:
    """Stand der vermerkten Felder vor einer Aenderung."""
    return {feld: getattr(p, feld) for feld in VERMERKTE_FELDER}


def vermerken(db: Session, p: Project, alt: dict) -> None:
    """Je geaendertes Feld ein Eintrag. Ohne Commit, der gehoert dem Aufrufer."""
    for feld, art in VERMERKTE_FELDER.items():
        neu = getattr(p, feld)
        if (alt.get(feld) or None) == (neu or None):
            continue
        db.add(ProjectLogEintrag(project_id=p.id, art=art, datum=today(),
                                 alt=_text(alt.get(feld)), neu=_text(neu)))


def vermerke(db: Session, p: Project, art: str, text: str | None = None) -> None:
    db.add(ProjectLogEintrag(project_id=p.id, art=art, datum=today(), text=_text(text)))


class EintragIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    datum: date | None = None


def _aus(e: ProjectLogEintrag) -> dict:
    return {"id": f"l{e.id}", "art": e.art, "datum": e.datum.isoformat(), "text": e.text,
            "alt": e.alt, "neu": e.neu, "zeit": e.created_at.isoformat() if e.created_at else None,
            "loeschbar": e.art == "eintrag"}


@router.get("/projects/{project_id}/logbuch")
def logbuch(
    project_id: int,
    tage: int = Query(365, ge=1, le=3650),
    me: Me = CurrentUser,
    db: Session = Depends(get_db),
) -> dict:
    """Eigene Eintraege, Vermerke, Durchsichten und erledigte Aufgaben, neueste zuerst."""
    p = _eigenes(db, me, project_id)
    ab = today() - timedelta(days=tage)
    eintraege = [_aus(e) for e in db.query(ProjectLogEintrag).filter(
        ProjectLogEintrag.project_id == p.id, ProjectLogEintrag.datum >= ab)]
    for r in db.query(ProjectReview).filter(ProjectReview.project_id == p.id,
                                            ProjectReview.review_date >= ab):
        eintraege.append({"id": f"r{r.id}", "art": "durchsicht", "datum": r.review_date.isoformat(),
                          "text": r.notes, "alt": None, "neu": r.decision,
                          "zeit": r.created_at.isoformat() if r.created_at else None, "loeschbar": False})
    try:
        erledigt = aufgaben_dienst.aufruf(me, "GET", "/api/aufgaben",
                                          params={"erledigte": "true", "projekt": p.slug}) or []
        aufgaben_fehlen = False
    except (aufgaben_dienst.AufgabenNichtErreichbar, httpx.HTTPStatusError):
        erledigt, aufgaben_fehlen = [], True
    for a in erledigt:
        tag = str(a.get("erledigt_am") or "")[:10]
        if not tag or tag < ab.isoformat():
            continue
        eintraege.append({"id": f"a{a['id']}", "art": "erledigt", "datum": tag, "text": a.get("titel"),
                          "alt": None, "neu": None, "zeit": a.get("erledigt_am"), "loeschbar": False,
                          "aufgabe": a["id"], "dauer_min": zeit.aufgabe_minuten(a)})
    eintraege.sort(key=lambda e: (e["datum"], e["zeit"] or ""), reverse=True)
    return {"eintraege": eintraege, "aufgaben_fehlen": aufgaben_fehlen}


@router.post("/projects/{project_id}/logbuch", status_code=201)
def eintrag_anlegen(project_id: int, payload: EintragIn, me: Me = CurrentUser,
                    db: Session = Depends(get_db)) -> dict:
    p = _eigenes(db, me, project_id)
    e = ProjectLogEintrag(project_id=p.id, art="eintrag", datum=payload.datum or today(),
                          text=payload.text.strip())
    db.add(e)
    db.commit()
    db.refresh(e)
    return _aus(e)


@router.delete("/projects/{project_id}/logbuch/{eintrag_id}", status_code=204)
def eintrag_loeschen(project_id: int, eintrag_id: int, me: Me = CurrentUser,
                     db: Session = Depends(get_db)) -> Response:
    """Nur eigene Eintraege; Vermerke sind Geschichte und bleiben."""
    p = _eigenes(db, me, project_id)
    e = db.get(ProjectLogEintrag, eintrag_id)
    if e is None or e.project_id != p.id:
        raise HTTPException(404, "Eintrag nicht gefunden")
    if e.art != "eintrag":
        raise HTTPException(409, "Vermerke des Dienstes bleiben stehen")
    db.delete(e)
    db.commit()
    return Response(status_code=204)


# ---------- Zeit ----------
def _hole(me: Me, slugs: list[str], von: date, bis: date) -> tuple[list, list, list, bool, bool]:
    """Termine, erledigte und offene Aufgaben der Projekte; dazu je Quelle „fehlt"."""
    termine = nachbarn.termine(me, slugs, von.isoformat(), (bis + timedelta(days=1)).isoformat())
    try:
        projekt = ",".join(slugs)
        erledigt = aufgaben_dienst.aufruf(me, "GET", "/api/aufgaben",
                                          params={"erledigte": "true", "projekt": projekt}) or []
        offen = aufgaben_dienst.aufruf(me, "GET", "/api/aufgaben", params={"projekt": projekt}) or []
        aufgaben_fehlen = False
    except (aufgaben_dienst.AufgabenNichtErreichbar, httpx.HTTPStatusError):
        erledigt, offen, aufgaben_fehlen = [], [], True
    return termine or [], erledigt, offen, termine is None, aufgaben_fehlen


@router.get("/projects/{project_id}/zeit")
def zeit_je_projekt(
    project_id: int,
    wochen: int = Query(8, ge=1, le=26),
    me: Me = CurrentUser,
    db: Session = Depends(get_db),
) -> dict:
    """Minuten je Woche fuer das Projekt samt Unterprojekten, gegen sein Wochenbudget.

    Budget: das eigene; hat das Projekt keins, die Summe der Unterprojekte.
    Ein Oberprojekt mit eigenem Budget zaehlt die Unterprojekte nicht dazu,
    sonst stuende dieselbe Stunde zweimal im Soll.
    """
    p = _eigenes(db, me, project_id)
    _, kinder = gliederung.eltern_und_kinder(db, me.sub)
    unten = gliederung.nachfahren(kinder, p.id)
    teil = [p] + (db.query(Project).filter(Project.id.in_(unten)).all() if unten else [])
    budget = p.weekly_time_budget_minutes or sum(q.weekly_time_budget_minutes or 0 for q in teil[1:])
    heute = today()
    von = zeit.wochenanfang(heute) - timedelta(weeks=wochen - 1)
    termine, erledigt, offen, termine_fehlen, aufgaben_fehlen = _hole(
        me, [q.slug for q in teil], von, zeit.wochenanfang(heute) + timedelta(days=6))
    ergebnis = zeit.auswerten(heute, wochen, budget, termine, erledigt, offen)
    ergebnis.update(budget_eigen=p.weekly_time_budget_minutes or 0,
                    termine_fehlen=termine_fehlen, aufgaben_fehlen=aufgaben_fehlen)
    return ergebnis


@router.get("/wochenbudget")
def wochenbudget(me: Me = CurrentUser, db: Session = Depends(get_db)) -> dict:
    """Diese Woche je Projekt mit Budget: verplant und geleistet gegen das Budget.

    Fuer die Projektliste und den Kalender; je Projekt nur sein eigener Bestand.
    """
    projekte = db.query(Project).filter(Project.owner == me.sub,
                                        Project.weekly_time_budget_minutes > 0).all()
    if not projekte:
        return {"projekte": [], "termine_fehlen": False, "aufgaben_fehlen": False}
    heute = today()
    anfang = zeit.wochenanfang(heute)
    termine, erledigt, offen, termine_fehlen, aufgaben_fehlen = _hole(
        me, [q.slug for q in projekte], anfang, anfang + timedelta(days=6))
    zeilen = []
    for q in projekte:
        r = zeit.auswerten(
            heute, 1, q.weekly_time_budget_minutes,
            [t for t in termine if t.get("projekt") == q.slug],
            [a for a in erledigt if a.get("projekt") == q.slug],
            [a for a in offen if a.get("projekt") == q.slug])
        zeilen.append({"id": q.id, "slug": q.slug, "name": q.name, "budget_min": q.weekly_time_budget_minutes,
                       **r["diese_woche"]})
    zeilen.sort(key=lambda z: z["name"].lower())
    return {"woche_von": anfang.isoformat(), "projekte": zeilen,
            "termine_fehlen": termine_fehlen, "aufgaben_fehlen": aufgaben_fehlen}
