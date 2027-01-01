"""Der Notiz-Tresor: verpackte Schluessel holen und einmal einrichten.

Eine Passphrase fuer Tagebuch und Notizen (Entscheid 2026-11-22). Dafuer
holt dieser Dienst die verpackten Pakete **lesend** beim tresor-api ab und
reicht sie durch; die Einträge des Tagebuchs fragt er nie an. Geoeffnet wird
alles im Geraet: Passphrase → Tagebuch-Schluessel → Notiz-Schluessel.

Fail-soft wie beim Aufgaben-Stand: antwortet das Tagebuch nicht, steht das
in ``tagebuch_status``, und die Oberflaeche sagt es, statt eine falsche
Passphrase zu vermuten.
"""

from __future__ import annotations


import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from saganta_dienst import tresor_wurzel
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

TRESOR_ZIELGRUPPE = "tresor-api"
TAGEBUCH_ZIELGRUPPE = "tagebuch-api"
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


class PassphraseAn(BaseModel):
    """Nur der Passphrase-Zweig, Grenzen wie im tresor-api (schemas.PassphraseAn), das Paket enger: ein verpackter AES-Schluessel ist 64 Zeichen lang."""

    kdf: str = Field(default="PBKDF2-SHA256", max_length=32)
    kdf_iterationen: int = Field(ge=310_000, le=10_000_000)
    salz_passphrase: str = Field(min_length=1, max_length=64)
    wrap_passphrase: str = Field(min_length=1, max_length=400)
    wrap_passphrase_iv: str = Field(min_length=1, max_length=32)


class WurzelAn(PassphraseAn):
    """Die ganze Wurzel eines neuen Kontos: Passphrase- und Notfallzettel-Zweig.

    Grenzen wie im tresor-api (schemas.TresorAn), die Pakete so eng wie beim
    Passphrase-Zweig.
    """

    salz_wiederherstellung: str = Field(min_length=1, max_length=64)
    wrap_wiederherstellung: str = Field(min_length=1, max_length=400)
    wrap_wiederherstellung_iv: str = Field(min_length=1, max_length=32)


class EingerichtetAus(BaseModel):
    versiegelt: int
    gemeinsames_buch_id: int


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


@router.post("/passphrase")
def passphrase_wechseln(daten: PassphraseAn, me: Me = Depends(verify_jwt)) -> dict:
    """Den neu verpackten Passphrase-Zweig an die Wurzel durchreichen.

    Seit das Tagebuch gestoppt ist, gibt es keine Oberflaeche mehr, die das
    Passwort aendert; der tresor-api liegt allein im internen Netz und hat
    keinen Browserweg. Verpackt wird im Geraet, hier laeuft nur das Paket
    durch. Der Wiederherstellungs-Zweig bleibt unberuehrt.

    Geschrieben wird nur dort, wo die Wurzel liegt (``passphrase_setzen``):
    ist der tresor-api unerreichbar, scheitert der Wechsel mit 503, statt auf
    den tagebuch-api durchzufallen.
    """
    zustand, pakete = tresor_wurzel.passphrase_setzen(
        me.sub,
        [
            (settings.tresor_api_url, TRESOR_ZIELGRUPPE),
            (settings.tagebuch_api_url, TAGEBUCH_ZIELGRUPPE),
        ],
        daten.model_dump(),
        settings.jwt_secret,
        settings.jwt_algorithm,
        einstellungen=settings,
    )
    if zustand == tresor_wurzel.FEHLT:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Noch kein Tresor eingerichtet.")
    if zustand != tresor_wurzel.OK:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Der Schluesseldienst antwortet nicht. Die Passphrase ist unveraendert.",
        )
    log.info("notiz_tresor.passphrase_gewechselt")
    return {"tagebuch_status": zustand, "tagebuch": pakete}


@router.put("/wurzel", status_code=status.HTTP_201_CREATED)
def wurzel_anlegen(daten: WurzelAn, me: Me = Depends(verify_jwt)) -> dict:
    """Die Tresor-Wurzel eines neuen Kontos anlegen, durchgereicht (seit 2026-12-28).

    Bis zum Stilllegen des Tagebuchs ging das nur in dessen Oberflaeche. Der
    Datenschluessel entsteht im Geraet und kommt hier nur verpackt durch.

    Geschrieben wird allein an den tresor-api, nie an den tagebuch-api. Ein
    zweites Anlegen lehnt der tresor-api ab (409), und das reicht dieser
    Dienst unveraendert weiter: eine neue Wurzel neben der alten machte
    Notizen und Kontakte unlesbar. Unerreichbar endet mit 503.
    """
    zustand, pakete = tresor_wurzel.wurzel_anlegen(
        me.sub,
        settings.tresor_api_url,
        TRESOR_ZIELGRUPPE,
        daten.model_dump(),
        settings.jwt_secret,
        settings.jwt_algorithm,
        einstellungen=settings,
    )
    if zustand == tresor_wurzel.SCHON_DA:
        raise HTTPException(status.HTTP_409_CONFLICT, "Es gibt bereits einen Tresor.")
    if zustand != tresor_wurzel.OK:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Der Schluesseldienst antwortet nicht. Es wurde nichts angelegt.",
        )
    log.info("notiz_tresor.wurzel_angelegt")
    return {"tagebuch_status": zustand, "tagebuch": pakete}
