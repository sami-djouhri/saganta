"""Der Notiz-Tresor: verpackte Schluessel holen und einmal einrichten.

Eine Passphrase fuer Tagebuch und Notizen (Entscheid 2026-11-22). Dafuer
holt dieser Dienst die verpackten Pakete **lesend** beim tagebuch-api ab und
reicht sie durch; die Einträge des Tagebuchs fragt er nie an. Geoeffnet wird
alles im Geraet: Passphrase → Tagebuch-Schluessel → Notiz-Schluessel.

Fail-soft wie beim Aufgaben-Stand: antwortet das Tagebuch nicht, steht das
in ``tagebuch_status``, und die Oberflaeche sagt es, statt eine falsche
Passphrase zu vermuten.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from jose import jwt
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db as db_modul
from .auth import Me, verify_jwt
from .config import settings
from .db import get_db
from .krypto import oeffentlich_pruefen
from .models import Notizbuch, NotizTresor
from .sicht import bestand_versiegeln

log = structlog.get_logger()
router = APIRouter()

TAGEBUCH_ZIELGRUPPE = "tagebuch-api"
FRIST_S = 4.0
GEMEINSAMES_BUCH = "Homelab"


class NotizSchluessel(BaseModel):
    nk_wrap: str = Field(min_length=20, max_length=200)
    nk_iv: str = Field(min_length=16, max_length=40)
    einwurf_pub: str = Field(min_length=40, max_length=400)
    einwurf_priv: str = Field(min_length=40, max_length=800)
    einwurf_priv_iv: str = Field(min_length=16, max_length=40)


class TresorAus(BaseModel):
    #: ``ok``, ``fehlt`` (im Tagebuch noch nicht eingerichtet) oder ``nicht_erreichbar``.
    tagebuch_status: str
    tagebuch: dict | None = None
    notizen: NotizSchluessel | None = None


class EingerichtetAus(BaseModel):
    versiegelt: int
    gemeinsames_buch_id: int


def _token(sub: str) -> str:
    jetzt_s = int(time.time())
    return jwt.encode(
        {"iss": "saganta", "sub": sub, "aud": TAGEBUCH_ZIELGRUPPE, "iat": jetzt_s, "exp": jetzt_s + 60},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def tagebuch_pakete(sub: str) -> tuple[str, dict | None]:
    """Die verpackten Tagebuch-Schluessel; (status, pakete)."""
    if not settings.tagebuch_api_url:
        return "nicht_erreichbar", None
    anfrage = urllib.request.Request(
        settings.tagebuch_api_url.rstrip("/") + "/api/tresor",
        headers={"Authorization": f"Bearer {_token(sub)}", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(anfrage, timeout=FRIST_S) as antwort:
            return "ok", json.loads(antwort.read())
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return "fehlt", None
        log.warning("tagebuch_tresor.fehler", status=exc.code)
        return "nicht_erreichbar", None
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        log.warning("tagebuch_tresor.nicht_erreichbar", fehler=repr(exc)[:200])
        return "nicht_erreichbar", None


def _schluessel_aus(t: NotizTresor) -> NotizSchluessel:
    return NotizSchluessel(
        nk_wrap=t.nk_wrap, nk_iv=t.nk_iv, einwurf_pub=t.einwurf_pub,
        einwurf_priv=t.einwurf_priv, einwurf_priv_iv=t.einwurf_priv_iv,
    )


@router.get("", response_model=TresorAus)
def lesen(me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> TresorAus:
    zustand, pakete = tagebuch_pakete(me.sub)
    t = db.get(NotizTresor, me.sub)
    return TresorAus(
        tagebuch_status=zustand, tagebuch=pakete, notizen=_schluessel_aus(t) if t else None
    )


@router.get("/einwurf")
def einwurf(me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> dict[str, str | None]:
    """Nur der oeffentliche Schluessel. ``None``: noch kein Tresor, Klartext gilt."""
    t = db.get(NotizTresor, me.sub)
    return {"einwurf_pub": t.einwurf_pub if t else None}


@router.put("", response_model=EingerichtetAus, status_code=status.HTTP_201_CREATED)
def einrichten(
    daten: NotizSchluessel, me: Me = Depends(verify_jwt), db: Session = Depends(get_db)
) -> EingerichtetAus:
    """Den Notiz-Tresor genau einmal anlegen und den Bestand versiegeln.

    Ein zweites Einrichten wird abgelehnt (409), aus demselben Grund wie im
    Tagebuch: ein neuer Notiz-Schluessel machte jede private Notiz unlesbar.

    In derselben Transaktion: alle Notizen ausserhalb gemeinsamer Buecher, ihre
    Staende und der Papierkorb werden mit dem neuen oeffentlichen Schluessel
    versiegelt, und das gemeinsame Buch „Homelab“ entsteht (oder wird, falls es
    das Buch schon gibt, als gemeinsam markiert). Danach schreibt der Dienst
    die Datei neu, damit kein alter Klartext in freien Seiten bleibt.
    """
    if db.get(NotizTresor, me.sub) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Es gibt bereits einen Notiz-Tresor.")
    oeffentlich_pruefen(daten.einwurf_pub)
    buch = db.scalar(
        select(Notizbuch).where(Notizbuch.owner_sub == me.sub, Notizbuch.name == GEMEINSAMES_BUCH)
    )
    if buch is None:
        buch = Notizbuch(owner_sub=me.sub, name=GEMEINSAMES_BUCH, gemeinsam=True)
        db.add(buch)
    else:
        buch.gemeinsam = True
    db.add(NotizTresor(owner_sub=me.sub, **daten.model_dump()))
    db.flush()
    # Das Buch „Homelab“ ist schon gemeinsam, bevor versiegelt wird: was
    # vorher darin lag, bleibt also lesbar. Bei einem Buch gleichen Namens,
    # das bisher privat gemeint war, ist das eine Entscheidung, die der Mensch
    # in der Oberflaeche sieht (das Buch traegt das Zeichen „gemeinsam“).
    anzahl = bestand_versiegeln(db, me.sub, daten.einwurf_pub)
    db.commit()
    db_modul.klartext_reste_tilgen()
    log.info("notiz_tresor.eingerichtet", versiegelt=anzahl)
    return EingerichtetAus(versiegelt=anzahl, gemeinsames_buch_id=buch.id)
