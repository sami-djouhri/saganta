"""Weekly Focus und KI-Endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from . import ai, aufgaben_dienst
from .auth import CurrentUser, Me
from .db import get_db
from .gliederung import eltern_und_kinder
from .models import Project
from .schemas import AISuggestOut

router = APIRouter()


def _owned(db: Session, me: Me, project_id: int) -> Project:
    p = db.get(Project, project_id)
    if not p or p.owner != me.sub:
        raise HTTPException(404, "project not found")
    return p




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
