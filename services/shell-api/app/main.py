from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from saganta_dienst import loeschen as loesch_mechanik
from saganta_dienst.zugriffslog import einrichten as zugriffslog_einrichten

from .config import settings
from .db import Base, engine, get_db, stillgelegte_tabellen_entfernen
from .routes_gate import router as gate_router
from .routes_konto_selbst import router as konto_selbst_router
from .routes_me import router as me_router
from .auth import verify_jwt
from .konto import PLAN as LOESCHPLAN

konto_router = loesch_mechanik.baue_router(LOESCHPLAN, Base.metadata, get_db, verify_jwt)

structlog.configure(processors=[structlog.processors.JSONRenderer()])
log = structlog.get_logger()

# Erfolgreiche Health-Pruefungen nicht ins Zugriffsprotokoll, sie stellten
# zuletzt 98-100 % aller Zeilen und machten echte Ereignisse unauffindbar.
# Fehlgeschlagene Pruefungen bleiben sichtbar.
zugriffslog_einrichten()


@asynccontextmanager
async def lebenszyklus(_: FastAPI):
    Base.metadata.create_all(engine)
    stillgelegte_tabellen_entfernen()
    log.info("shell-api.startup", cors=settings.cors_origins)
    yield


app = FastAPI(
    lifespan=lebenszyklus,
    title="Saganta Shell-API",
    version="0.1.0",
    description="User-Settings, App-Registry und Koerperdaten für die Saganta-Suite.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


Instrumentator().instrument(app).expose(
    app, endpoint="/metrics", include_in_schema=False, tags=["observability"]
)


@app.get("/healthz")
@app.get("/health")
def healthz() -> dict[str, object]:
    return {"ok": True, "service": "saganta-shell-api"}


@app.get("/health/ready")
def health_ready() -> JSONResponse:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return JSONResponse({"ok": True, "service": "saganta-shell-api", "db": "ok"})
    except Exception as exc:
        return JSONResponse(
            {"ok": False, "service": "saganta-shell-api", "db": "error", "error": str(exc)[:200]},
            status_code=503,
        )


app.include_router(me_router, prefix="/api", tags=["me"])
app.include_router(gate_router, prefix="/api", tags=["gate"])
# Koerperdaten (/api/me/koerper) und Loeschantrag (/api/loeschantrag).
app.include_router(konto_selbst_router, prefix="/api", tags=["konto-selbst"])
# Auskunft und Loeschung des eigenen Bestands. Der Loeschweg steht in konto.py,
# die Mechanik dahinter in saganta_dienst.loeschen.
app.include_router(konto_router, prefix="/api/konto", tags=["konto"])
