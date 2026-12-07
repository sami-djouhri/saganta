"""Weekly Focus und KI-Endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from . import ai, aufgaben_dienst
from .auth import CurrentUser, Me
from .db import get_db
from .focus import set_focus
from .gliederung import eltern_und_kinder
from .models import Project
from .schemas import AISuggestOut, WeeklyFocusIn, WeeklyFocusOut

router = APIRouter()


def _owned(db: Session, me: Me, project_id: int) -> Project:
    p = db.get(Project, project_id)
    if not p or p.owner != me.sub:
        raise HTTPException(404, "project not found")
    return p


# ---------- Weekly Focus ----------
@router.get("/focus", response_model=WeeklyFocusOut)
def get_focus(week: str | None = None, me: Me = CurrentUser, db: Session = Depends(get_db)) -> WeeklyFocusOut:
    from .focus import lesen

    return WeeklyFocusOut.model_validate(lesen(db, me.sub, week))


@router.put("/focus", response_model=WeeklyFocusOut)
def put_focus(payload: WeeklyFocusIn, me: Me = CurrentUser, db: Session = Depends(get_db)) -> WeeklyFocusOut:
    # nur eigene Projekte zulassen
    for pid in payload.project_ids + payload.maintenance_project_ids:
        _owned(db, me, pid)
    wf = set_focus(
        db, me.sub, payload.project_ids, payload.maintenance_project_ids, payload.week_iso
    )
    return WeeklyFocusOut.model_validate(wf)



# ---------- AI ----------
@router.get("/projects/{project_id}/ai/shutdown", response_model=AISuggestOut)
async def ai_shutdown(project_id: int, me: Me = CurrentUser, db: Session = Depends(get_db)) -> AISuggestOut:
    p = _owned(db, me, project_id)
    aufgaben, unbekannt = await run_in_threadpool(aufgaben_dienst.quelle_projekt, me, p.slug)
    return await ai.suggest_shutdown(p, aufgaben, unbekannt)


@router.get("/projects/{project_id}/ai/deadline-plan", response_model=AISuggestOut)
async def ai_deadline(project_id: int, me: Me = CurrentUser, db: Session = Depends(get_db)) -> AISuggestOut:
    p = _owned(db, me, project_id)
    aufgaben, unbekannt = await run_in_threadpool(aufgaben_dienst.quelle_projekt, me, p.slug)
    return await ai.suggest_deadline_plan(p, aufgaben, unbekannt)


@router.get("/projects/{project_id}/ai/review", response_model=AISuggestOut)
async def ai_review(project_id: int, me: Me = CurrentUser, db: Session = Depends(get_db)) -> AISuggestOut:
    p = _owned(db, me, project_id)
    aufgaben, unbekannt = await run_in_threadpool(aufgaben_dienst.quelle_projekt, me, p.slug)
    _, kinder = eltern_und_kinder(db, me.sub)
    return await ai.review_summary(p, aufgaben, unbekannt, bool(kinder.get(p.id)))
