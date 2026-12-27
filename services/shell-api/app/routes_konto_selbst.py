"""Was ein Konto ueber sich selbst verwaltet: Koerperdaten und den Loeschantrag.

Beide Wege nehmen den Mandanten ausschliesslich aus dem Token; es gibt keinen
Parameter, mit dem ein Aufrufer einen fremden `sub` nennen koennte.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import CurrentUser
from .config import settings
from .db import get_db
from .models import Koerper, Loeschantrag
from .schemas import Me

router = APIRouter()


# ── Koerperdaten ─────────────────────────────────────────────────────────


class KoerperDaten(BaseModel):
    geburtsdatum: date | None = None
    groesse_cm: float | None = Field(default=None, ge=50, le=260)
    gewicht_kg: float | None = Field(default=None, ge=20, le=400)
    koerperfett_pct: float | None = Field(default=None, ge=2, le=70)
    geschlecht: str | None = Field(default=None, pattern="^[mw]$")


class KoerperAus(KoerperDaten):
    aktualisiert_am: datetime | None = None


def _aus(k: Koerper | None) -> KoerperAus:
    if k is None:
        return KoerperAus()
    return KoerperAus(
        geburtsdatum=k.geburtsdatum,
        groesse_cm=k.groesse_cm,
        gewicht_kg=k.gewicht_kg,
        koerperfett_pct=k.koerperfett_pct,
        geschlecht=k.geschlecht,
        aktualisiert_am=k.aktualisiert_am,
    )


def _etag(k: Koerper | None) -> str:
    """Stand der Zeile fuer If-Match, aus `aktualisiert_am` (kein eigenes
    Versionsfeld). Ohne Zeile ein fester Wert, damit auch das erste Anlegen
    bedingt gehen kann."""
    return f'"{k.aktualisiert_am.isoformat()}"' if k is not None and k.aktualisiert_am else '"leer"'


@router.get("/me/koerper", response_model=KoerperAus)
def koerper_lesen(
    response: Response, user: Me = CurrentUser, db: Session = Depends(get_db)
) -> KoerperAus:
    """Ohne Zeile kommen lauter leere Felder, kein 404: „nichts angegeben" ist ein Zustand."""
    k = db.get(Koerper, user.sub)
    response.headers["ETag"] = _etag(k)
    return _aus(k)


@router.patch("/me/koerper", response_model=KoerperAus)
def koerper_setzen(
    daten: KoerperDaten,
    response: Response,
    user: Me = CurrentUser,
    db: Session = Depends(get_db),
    if_match: str | None = Header(default=None),
) -> KoerperAus:
    """Setzt nur die mitgeschickten Felder; ein ausdrueckliches `null` leert eines.

    PATCH und nicht PUT: Fitness schreibt nach einer Messung nur das Gewicht,
    MealPrep das ganze Formular. Mit PUT loeschte die Messung das Geburtsdatum.

    Mit `If-Match` (ETag aus GET/PATCH) wird nur geschrieben, wenn die Zeile
    seitdem unveraendert ist, sonst 412. Ein Nachreicher nach einem Fehler
    drehte vorher einen neueren Wert zurueck. Ohne `If-Match` wie bisher.
    """
    werte = daten.model_dump(exclude_unset=True)
    k = db.get(Koerper, user.sub)
    if if_match is not None:
        if if_match.removeprefix("W/").strip() != _etag(k):
            raise HTTPException(412, "Koerperdaten wurden inzwischen geaendert")
        if k is not None:
            # Vergleich und Schreiben in einem UPDATE: zwischen Lesen und
            # Schreiben darf niemand anderes durchrutschen.
            treffer = db.execute(
                update(Koerper)
                .where(Koerper.sub == user.sub, Koerper.aktualisiert_am == k.aktualisiert_am)
                .values(**werte, aktualisiert_am=datetime.now(timezone.utc))
                .execution_options(synchronize_session=False)
            ).rowcount
            if treffer != 1:
                db.rollback()
                raise HTTPException(412, "Koerperdaten wurden inzwischen geaendert")
            db.commit()
            db.refresh(k)
            response.headers["ETag"] = _etag(k)
            return _aus(k)
    k = k or Koerper(sub=user.sub)
    for feld, wert in werte.items():
        setattr(k, feld, wert)
    k.aktualisiert_am = datetime.now(timezone.utc)
    db.add(k)
    try:
        db.commit()
    except IntegrityError as fehler:  # paralleles erstes Anlegen
        db.rollback()
        raise HTTPException(409, "Koerperdaten wurden parallel angelegt") from fehler
    db.refresh(k)
    response.headers["ETag"] = _etag(k)
    return _aus(k)


# ── Loeschantrag ─────────────────────────────────────────────────────────


class AntragAus(BaseModel):
    moeglich: bool
    grund: str | None = None
    gestellt_am: datetime | None = None
    faellig_am: datetime | None = None
    letzter_fehler: str | None = None
    bedenkzeit_tage: int


class AntragEin(BaseModel):
    bestaetigung: str


_BESTAETIGUNG = "KONTO LOESCHEN"


def _sperrgrund(sub: str) -> str | None:
    if not settings.owner_sub:
        return "Der Hausbetreiber ist in diesem Dienst nicht eingetragen; Löschanträge sind deshalb aus."
    if sub == settings.owner_sub:
        return "Das ist das Hauskonto. Daran hängen Kalender und Weckkette, es lässt sich nicht löschen."
    return None


def _antrag_aus(sub: str, a: Loeschantrag | None) -> AntragAus:
    grund = _sperrgrund(sub)
    return AntragAus(
        moeglich=grund is None,
        grund=grund,
        gestellt_am=a.gestellt_am if a else None,
        faellig_am=a.faellig_am if a else None,
        letzter_fehler=a.letzter_fehler if a else None,
        bedenkzeit_tage=settings.loeschantrag_bedenkzeit_tage,
    )


@router.get("/loeschantrag", response_model=AntragAus)
def antrag_lesen(user: Me = CurrentUser, db: Session = Depends(get_db)) -> AntragAus:
    return _antrag_aus(user.sub, db.get(Loeschantrag, user.sub))


@router.post("/loeschantrag", response_model=AntragAus, status_code=201)
def antrag_stellen(
    ein: AntragEin, user: Me = CurrentUser, db: Session = Depends(get_db)
) -> AntragAus:
    """Legt den Antrag an. Ein zweiter Aufruf aendert die Frist nicht."""
    if ein.bestaetigung.strip().upper() != _BESTAETIGUNG:
        raise HTTPException(400, f'Bestätigung erforderlich: "{_BESTAETIGUNG}".')
    grund = _sperrgrund(user.sub)
    if grund:
        raise HTTPException(403, grund)
    a = db.get(Loeschantrag, user.sub)
    if a is None:
        jetzt = datetime.now(timezone.utc)
        a = Loeschantrag(
            sub=user.sub,
            gestellt_am=jetzt,
            faellig_am=jetzt + timedelta(days=settings.loeschantrag_bedenkzeit_tage),
        )
        db.add(a)
        db.commit()
        db.refresh(a)
    return _antrag_aus(user.sub, a)


@router.delete("/loeschantrag", response_model=AntragAus)
def antrag_zuruecknehmen(user: Me = CurrentUser, db: Session = Depends(get_db)) -> AntragAus:
    a = db.get(Loeschantrag, user.sub)
    if a is not None:
        db.delete(a)
        db.commit()
    return _antrag_aus(user.sub, None)
