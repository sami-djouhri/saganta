"""Nur lesender Dienst-Zugang: die heute faelligen Aufgaben eines festen Kontos.

Wofuer: life-ops zeigt in /today die offenen Aufgaben des Tages. Dieser Dienst
kennt sonst nur Nutzer-JWT, und ein Schluessel, mit dem sich solche Token
stempeln liessen, waere ein Schreibzugang zu allem. Deshalb ein eigenes Token,
das genau eine Abfrage kann: lesen, ein Konto, nur der Tag.

* ``LESEZUGANG_TOKEN`` und ``LESEZUGANG_SUB`` stehen in der ``.env``. Fehlt
  eines davon, gibt es die Route nicht (404), statt offen zu stehen.
* Das Konto kommt aus der Konfiguration, nie aus der Anfrage: wer das Token
  hat, sieht trotzdem nur dieses eine Konto.
* Geliefert werden nur Titel, Faelligkeit, Plantag, Prioritaet und Projekt.
  Notizen bleiben hier, sie koennen Privates tragen.
* Nur aus dem Kernnetz: der Tardis-Vhost ``aufgaben-api.home.arpa`` reicht
  mit ``location /`` alles durch und setzt dabei immer ``X-Forwarded-For``.
  Eine Anfrage mit diesem Kopf kam also ueber den Proxy und bekommt 404, auch
  mit richtigem Token. life-ops ruft direkt in cc-core, ohne den Kopf.
"""
from __future__ import annotations

import hmac
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from saganta_dienst.auth import Me

from .config import settings
from .db import get_db
from .models import Aufgabe
from .routes import _wartende
from .schemas import BERLIN

router = APIRouter()

#: Hoechstens so viele Eintraege je Antwort. /today zeigt ohnehin nur die ersten.
HOECHSTENS = 50

_PRIO = {"hoch": 0, "mittel": 1, "niedrig": 2}


class HeuteEintrag(BaseModel):
    id: str
    titel: str
    faellig: date | None
    tag: date | None
    prioritaet: str
    projekt: str | None
    ueberfaellig: bool


class HeuteAntwort(BaseModel):
    stichtag: date
    anzahl: int
    aufgaben: list[HeuteEintrag]


def _pruefe(token: str | None, weitergeleitet: str | None) -> str:
    soll = settings.lesezugang_token
    sub = settings.lesezugang_sub
    if not soll or not sub or weitergeleitet is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    if not token or not hmac.compare_digest(token.encode("utf-8"), soll.encode("utf-8")):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Dienst-Token fehlt oder stimmt nicht")
    return sub


def faellige(db: Session, sub: str, stichtag: date, voraus_tage: int = 0) -> list[Aufgabe]:
    """Offen und ueberfaellig, faellig bis Stichtag + voraus_tage oder fuer heute geplant.

    Wartende Aufgaben fehlen: sie sind gerade nicht dran.
    """
    bis = stichtag + timedelta(days=voraus_tage)
    treffer = list(db.execute(
        select(Aufgabe).where(
            Aufgabe.owner_sub == sub,
            Aufgabe.erledigt.is_(False),
            or_(Aufgabe.faellig <= bis, Aufgabe.tag == stichtag),
        )
    ).scalars())
    wartend = _wartende(db, Me(sub=sub), treffer, stichtag)
    offen = [a for a in treffer if a.id not in wartend]
    offen.sort(key=lambda a: (a.faellig or stichtag, _PRIO.get(a.prioritaet, 1), a.titel))
    return offen


@router.get("/heute", response_model=HeuteAntwort)
def heute(
    voraus_tage: int = Query(0, ge=0, le=7, description="auch was in so vielen Tagen faellig ist"),
    x_dienst_token: str | None = Header(None),
    x_forwarded_for: str | None = Header(None),
    db: Session = Depends(get_db),
) -> HeuteAntwort:
    sub = _pruefe(x_dienst_token, x_forwarded_for)
    stichtag = datetime.now(BERLIN).date()
    offen = faellige(db, sub, stichtag, voraus_tage)
    return HeuteAntwort(
        stichtag=stichtag,
        anzahl=len(offen),
        aufgaben=[
            HeuteEintrag(
                id=a.id, titel=a.titel, faellig=a.faellig, tag=a.tag,
                prioritaet=a.prioritaet, projekt=a.projekt,
                ueberfaellig=bool(a.faellig and a.faellig < stichtag),
            )
            for a in offen[:HOECHSTENS]
        ],
    )
