"""Saganta Tresor-API: verwahrt die verpackten Schluessel, sonst nichts.

Eine Passphrase oeffnet Tagebuch, Notizen und Kontakte. Die Wurzel dafuer, der
unter Passphrase und Wiederherstellungsschluessel verpackte Datenschluessel,
liegt hier. Aufrufer sind notizen-api und kontakte-api, die die Pakete lesend
durchreichen; geoeffnet wird ausschliesslich im Geraet.

Der Dienst haengt allein im internen Netz ``tresor-net`` und hat damit keinen
Weg nach draussen (Begruendung in infra/docker-compose.yml am Dienst).
"""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from saganta_dienst import loeschen as loesch_mechanik
from saganta_dienst.zugriffslog import einrichten as zugriffslog_einrichten
from sqlalchemy import text

from .auth import verify_jwt
from .db import Base, engine, get_db, init_db
from .konto import PLAN as LOESCHPLAN
from .routes_tresor import router as tresor_router

konto_router = loesch_mechanik.baue_router(LOESCHPLAN, Base.metadata, get_db, verify_jwt)

structlog.configure(processors=[structlog.processors.JSONRenderer()])
log = structlog.get_logger()

# Nimmt das Rauschen der Health-Pruefungen aus dem Zugriffslog.
zugriffslog_einrichten()

DIENST = "saganta-tresor-api"


@asynccontextmanager
async def lebenszyklus(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    log.info("tresor-api.startup")
    yield


app = FastAPI(
    title="Saganta Tresor-API",
    version="0.1.0",
    description=(
        "Verwahrt die verpackten Schluessel, aus denen Tagebuch, Notizen und "
        "Kontakte im Geraet ihren Datenschluessel gewinnen. Der Dienst kann "
        "keinen davon oeffnen."
    ),
    lifespan=lebenszyklus,
)

Instrumentator().instrument(app).expose(
    app, endpoint="/metrics", include_in_schema=False, tags=["observability"]
)


@app.get("/healthz")
@app.get("/health")
def healthz() -> dict[str, object]:
    return {"ok": True, "service": DIENST}


@app.get("/health/ready")
def health_ready() -> JSONResponse:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return JSONResponse({"ok": True, "service": DIENST, "db": "ok"})
    except Exception as exc:
        return JSONResponse(
            {"ok": False, "service": DIENST, "db": "error", "error": str(exc)[:200]},
            status_code=503,
        )


app.include_router(tresor_router, prefix="/api/tresor", tags=["tresor"])
# Auskunft und Loeschung des eigenen Bestands (konto.py).
app.include_router(konto_router, prefix="/api/konto", tags=["konto"])
