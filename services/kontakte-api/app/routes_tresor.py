"""Der Kontakt-Tresor: verpackte Schluessel holen und einmal einrichten.

Eine Passphrase fuer Tagebuch, Notizen und Kontakte (Entscheid
2026-11-22, Vorbild ``notizen-api/app/routes_tresor.py``). Dafuer holt dieser
Dienst die verpackten Pakete **lesend** beim tresor-api ab und reicht sie
durch; die Eintraege des Tagebuchs fragt er nie an. Geoeffnet wird alles im
Geraet: Passphrase -> Tagebuch-Schluessel -> Kontakt-Schluessel.

Fail-soft: antwortet das Tagebuch nicht, steht das in ``tagebuch_status``,
und die Oberflaeche sagt es, statt eine falsche Passphrase zu vermuten.
"""
from __future__ import annotations


import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from saganta_dienst import tresor_wurzel
from sqlalchemy.orm import Session

from . import abgleich
from . import db as db_modul
from .auth import Me, verify_jwt
from .config import settings
from .db import get_db
from .krypto import oeffentlich_pruefen
from .models import KontaktTresor
from .sicht import bestand_versiegeln

log = structlog.get_logger()
router = APIRouter()

TRESOR_ZIELGRUPPE = "tresor-api"
TAGEBUCH_ZIELGRUPPE = "tagebuch-api"


class KontaktSchluessel(BaseModel):
    kk_wrap: str = Field(min_length=20, max_length=200)
    kk_iv: str = Field(min_length=16, max_length=40)
    einwurf_pub: str = Field(min_length=40, max_length=400)
    einwurf_priv: str = Field(min_length=40, max_length=800)
    einwurf_priv_iv: str = Field(min_length=16, max_length=40)


class TresorAus(BaseModel):
    #: ``ok``, ``fehlt`` (im Tagebuch noch nicht eingerichtet) oder ``nicht_erreichbar``.
    tagebuch_status: str
    tagebuch: dict | None = None
    kontakte: KontaktSchluessel | None = None


class EingerichtetAus(BaseModel):
    versiegelt: int


def tagebuch_pakete(sub: str) -> tuple[str, dict | None]:
    """Die verpackten Wurzel-Schluessel; (status, pakete).

    Erst der tresor-api, dahinter der tagebuch-api als Rueckweg, bis dessen
    URL leer ist (saganta_dienst.tresor_wurzel). Der Name bleibt, weil das
    Antwortfeld ``tagebuch`` heisst und die Oberflaeche daran haengt.
    """
    return tresor_wurzel.pakete_holen(
        sub,
        [
            (settings.tresor_api_url, TRESOR_ZIELGRUPPE),
            (settings.tagebuch_api_url, TAGEBUCH_ZIELGRUPPE),
        ],
        settings.jwt_secret,
        settings.jwt_algorithm,
        einstellungen=settings,
    )


def _schluessel_aus(t: KontaktTresor) -> KontaktSchluessel:
    return KontaktSchluessel(
        kk_wrap=t.kk_wrap, kk_iv=t.kk_iv, einwurf_pub=t.einwurf_pub,
        einwurf_priv=t.einwurf_priv, einwurf_priv_iv=t.einwurf_priv_iv,
    )


@router.get("", response_model=TresorAus)
def lesen(me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> TresorAus:
    zustand, pakete = tagebuch_pakete(me.sub)
    t = db.get(KontaktTresor, me.sub)
    return TresorAus(tagebuch_status=zustand, tagebuch=pakete, kontakte=_schluessel_aus(t) if t else None)


@router.get("/einwurf")
def einwurf(me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> dict[str, str | None]:
    """Nur der oeffentliche Schluessel. ``None``: noch kein Tresor, Klartext gilt."""
    t = db.get(KontaktTresor, me.sub)
    return {"einwurf_pub": t.einwurf_pub if t else None}


@router.put("", response_model=EingerichtetAus, status_code=status.HTTP_201_CREATED)
def einrichten(
    daten: KontaktSchluessel, me: Me = Depends(verify_jwt), db: Session = Depends(get_db)
) -> EingerichtetAus:
    """Den Kontakt-Tresor genau einmal anlegen und den Bestand versiegeln.

    Ein zweites Einrichten wird abgelehnt (409): ein neuer Kontakt-Schluessel
    machte jeden verschluesselten Kontakt unlesbar.

    In derselben Transaktion werden alle Kontakte des Kontos samt Papierkorb
    mit dem neuen oeffentlichen Schluessel versiegelt. Danach schreibt der
    Dienst die Datei neu, damit kein alter Klartext in freien Seiten bleibt,
    und gibt dem Kalender den Spiegel ohne Namen.
    """
    if db.get(KontaktTresor, me.sub) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Es gibt bereits einen Kontakt-Tresor.")
    oeffentlich_pruefen(daten.einwurf_pub)
    db.add(KontaktTresor(owner_sub=me.sub, **daten.model_dump()))
    db.flush()
    anzahl = bestand_versiegeln(db, me.sub, daten.einwurf_pub)
    db.commit()
    db_modul.klartext_reste_tilgen()
    abgleich.abgleichen(db, me)
    log.info("kontakt_tresor.eingerichtet", versiegelt=anzahl)
    return EingerichtetAus(versiegelt=anzahl)
