"""Routen von Saganta Kontakte. Jede Abfrage filtert auf den ``sub`` des Tokens."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import httpx
import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
import base64
import binascii
import secrets

from sqlalchemy import String, cast, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from saganta_dienst.suchmuster import ESCAPE, enthaelt

from . import abgleich, kalender, mehrfach, orte, sicht
from .auth import Me, verify_jwt
from .config import settings
from .db import get_db
from .krypto import chiffre_pruefen, einwerfen
from .models import Kontakt, jetzt
from .schemas import (
    Anstehend,
    Bild,
    Fundtermin,
    KLARTEXT_FELDER,
    KontaktAenderung,
    KontaktChiffre,
    KontaktAus,
    KontaktListe,
    KontaktNeu,
    KontaktVerweis,
    Ort,
    OrtAnfrage,
    OrtFund,
    Orte,
    SammelErgebnis,
    Sammelauswahl,
    UmzugErgebnis,
)
from .tage import naechster, tage_von

log = structlog.get_logger()
router = APIRouter()

#: Felder, deren Aenderung den Kalender betrifft. Nur dann wird abgeglichen.
_KALENDER_FELDER = {"name", "geburtstag", "jahrestage", "spiegel"}


def _hat_tage(k: Kontakt) -> bool:
    return bool(k.geburtstag or k.jahrestage or k.spiegel)


def _verschluesselt_setzen(db: Session, me: Me, k: Kontakt, chiffre: str) -> None:
    """Ein Chiffrat uebernehmen; ohne Tresor waere es fuer immer unlesbar."""
    if sicht.tresor_von(db, me.sub) is None:
        # Wie im Tagebuch (409 ohne Tresor): ein Chiffrat, zu dem kein
        # verpackter Schluessel existiert, ist Verlust mit Erfolgsmeldung.
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Kein Kontakt-Tresor: erst entsperren, dann verschluesselt speichern.")
    k.chiffre = chiffre_pruefen(chiffre)
    sicht.klartext_leeren(k)


def _stand_pruefen(k: Kontakt, stand: int | None) -> None:
    """Ein Client mit aelterem Stand der Felder ueberschreibt kein neueres Chiffrat.

    Der Dienst sieht nicht hinein; ein Client, der die Listen nicht kennt,
    haette sie beim Entschluesseln verworfen und verschluesselte jetzt ohne sie.
    """
    stand = stand or 1
    if (k.felder_stand or 1) > stand:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Der Kontakt hat Felder, die diese App nicht kennt; bitte die App aktualisieren.")
    k.felder_stand = max(stand, k.felder_stand or 1)


def _json_felder(daten: dict) -> dict:
    """Pydantic-Objekte in JSON-Listen fuer die JSON-Spalten."""
    for feld in ("jahrestage", "termine"):
        if feld in daten and daten[feld] is not None:
            daten[feld] = [
                {k: (v.isoformat() if isinstance(v, date) else v) for k, v in eintrag.items()}
                for eintrag in daten[feld]
            ]
    return daten


def _ort_setzen(k: Kontakt, gesetzt: dict, adresse_neu: bool) -> None:
    """Wohnort nach einer Aenderung: von Hand gesetzt oder aus der Adresse.

    Nur eine GEAENDERTE Adresse loest eine neue Suche aus. Die Android-App
    schickt beim Speichern alle Felder mit; wuerde schon das Mitschicken neu
    suchen, ginge jeder von Hand gesetzte Punkt beim naechsten Speichern verloren.
    """
    if "lat" in gesetzt or "lon" in gesetzt:
        lat, lon = gesetzt.get("lat"), gesetzt.get("lon")
        if (lat is None) != (lon is None):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                "lat und lon nur zusammen setzen")
        if lat is not None:
            k.lat, k.lon = lat, lon
            k.ort_stand = k.ort_genauigkeit = "hand"
            return
        orte.zuruecksetzen(k)
    elif adresse_neu:
        orte.zuruecksetzen(k)
    else:
        return
    # Faellt die Adresssuche aus, bleibt ``ort_stand`` leer, und der
    # Hintergrundlauf holt die Suche nach.
    orte.suchen(k)


def _eigener(db: Session, me: Me, kontakt_id: str, *, geloescht: bool = False) -> Kontakt:
    k = db.get(Kontakt, kontakt_id)
    if k is None or k.owner_sub != me.sub or (k.geloescht_am is not None) != geloescht:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kontakt nicht gefunden")
    return k


def _papierkorb_leeren(db: Session, me: Me) -> None:
    grenze = jetzt() - timedelta(days=settings.papierkorb_tage)
    db.execute(delete(Kontakt).where(
        Kontakt.owner_sub == me.sub, Kontakt.geloescht_am.is_not(None),
        Kontakt.geloescht_am < grenze,
    ))
    db.commit()


@router.get("/kontakte", response_model=KontaktListe)
def liste(
    suche: str | None = Query(default=None, max_length=100),
    gruppe: str | None = Query(default=None, max_length=60),
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> KontaktListe:
    """Die Kontakte des Aufrufers.

    ``suche`` und ``gruppe`` filtern nur unverschluesselte Kontakte; die
    verschluesselten kommen immer mit, gefiltert wird dann im Geraet.
    """
    q = select(Kontakt).where(Kontakt.owner_sub == me.sub, Kontakt.geloescht_am.is_(None))
    privat = Kontakt.chiffre.is_not(None)
    if gruppe:
        q = q.where(or_(privat, Kontakt.gruppe == gruppe))
    if suche and suche.strip():
        muster = enthaelt(suche.strip().lower())
        q = q.where(or_(
            privat,
            func.lower(Kontakt.name).like(muster, escape=ESCAPE),
            func.lower(func.coalesce(Kontakt.email, "")).like(muster, escape=ESCAPE),
            func.coalesce(Kontakt.telefon, "").like(muster, escape=ESCAPE),
            func.lower(func.coalesce(Kontakt.adresse, "")).like(muster, escape=ESCAPE),
            func.lower(func.coalesce(Kontakt.gruppe, "")).like(muster, escape=ESCAPE),
            *(func.lower(func.coalesce(cast(spalte, String), "")).like(muster, escape=ESCAPE)
              for spalte in (Kontakt.telefone, Kontakt.emails, Kontakt.adressen)),
        ))
    kontakte = db.scalars(q.order_by(func.lower(Kontakt.name))).all()
    return KontaktListe(
        kontakte=[KontaktAus.model_validate(k) for k in kontakte],
        kalender_aktuell=not abgleich.offen(db, me.sub),
    )


@router.post("/kontakte", response_model=KontaktAus, status_code=status.HTTP_201_CREATED)
def anlegen(
    daten: KontaktNeu,
    response: Response,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> Kontakt:
    """Legt an. Mit ``herkunft`` ist der Aufruf wiederholbar: gibt es den Kontakt
    dieser Herkunft schon, kommt er mit 200 zurueck, auch aus dem Papierkorb.
    So legt ein nach Verbindungsabriss wiederholter Postausgang nichts doppelt an,
    und ein geloeschter Telefonbuch-Kontakt kehrt nicht von selbst zurueck."""
    if daten.herkunft:
        vorhanden = _nach_herkunft(db, me, daten.herkunft)
        if vorhanden is not None:
            response.status_code = status.HTTP_200_OK
            return vorhanden
    felder = _json_felder(daten.model_dump())
    tresor = sicht.tresor_von(db, me.sub)
    if daten.chiffre is not None:
        k = Kontakt(owner_sub=me.sub, name="", herkunft=daten.herkunft, termine=felder["termine"],
                    spiegel=felder["spiegel"], felder_stand=daten.felder_stand or 1)
        _verschluesselt_setzen(db, me, k, daten.chiffre)
    else:
        k = Kontakt(owner_sub=me.sub, **{f: w for f, w in felder.items()
                                         if f not in ("lat", "lon", "chiffre", "spiegel", "felder_stand")})
        k.felder_stand = daten.felder_stand or 1
        mehrfach.angleichen(k, {f: felder[f] for f in daten.model_fields_set if f in felder})
        if tresor is not None:
            # Klartext von einem aelteren Client: sofort versiegeln. Die
            # Adresssuche entfaellt, die Adresse soll den Dienst nicht beschaeftigen.
            sicht.versiegeln(k, tresor.einwurf_pub)
        else:
            _ort_setzen(k, {f: felder[f] for f in ("lat", "lon") if felder[f] is not None},
                        adresse_neu=bool(k.adresse))
    db.add(k)
    try:
        db.commit()
    except IntegrityError:
        # Zwei gleichzeitige Wiederholungen: die zweite bekommt die erste.
        db.rollback()
        vorhanden = _nach_herkunft(db, me, daten.herkunft) if daten.herkunft else None
        if vorhanden is None:
            raise
        response.status_code = status.HTTP_200_OK
        return vorhanden
    db.refresh(k)
    if _hat_tage(k):
        abgleich.abgleichen(db, me)
    return k


def _nach_herkunft(db: Session, me: Me, herkunft: str) -> Kontakt | None:
    return db.scalars(select(Kontakt).where(
        Kontakt.owner_sub == me.sub, Kontakt.herkunft == herkunft,
    )).first()


@router.get("/kontakte/{kontakt_id}", response_model=KontaktAus)
def lesen(kontakt_id: str, me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> Kontakt:
    return _eigener(db, me, kontakt_id)


@router.patch("/kontakte/{kontakt_id}", response_model=KontaktAus)
def aendern(
    kontakt_id: str,
    daten: KontaktAenderung,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> Kontakt:
    k = _eigener(db, me, kontakt_id)
    gesetzt = _json_felder(daten.model_dump(exclude_unset=True))
    if "chiffre" in gesetzt:
        if gesetzt["chiffre"] is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "chiffre laesst sich nicht leeren")
        _stand_pruefen(k, gesetzt.get("felder_stand"))
        _verschluesselt_setzen(db, me, k, gesetzt["chiffre"])
        k.spiegel = gesetzt.get("spiegel", k.spiegel)
        if "termine" in gesetzt:
            k.termine = gesetzt["termine"]
        db.commit()
        db.refresh(k)
        abgleich.abgleichen(db, me)
        return k
    if k.chiffre is not None and gesetzt.keys() & set(KLARTEXT_FELDER):
        # Ein aelterer Client sieht leere Felder und schriebe sie zurueck.
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Der Kontakt ist verschluesselt; bitte die App aktualisieren.")
    if "name" in gesetzt and not gesetzt["name"]:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Name darf nicht leer sein")
    adresse_vorher = k.adresse
    for feld, wert in gesetzt.items():
        if feld not in ("lat", "lon", "felder_stand"):
            setattr(k, feld, wert)
    if "felder_stand" in gesetzt:
        k.felder_stand = max(gesetzt["felder_stand"] or 1, k.felder_stand or 1)
    mehrfach.angleichen(k, gesetzt)
    _ort_setzen(k, gesetzt, adresse_neu=k.adresse != adresse_vorher)
    db.commit()
    db.refresh(k)
    if _KALENDER_FELDER & gesetzt.keys():
        abgleich.abgleichen(db, me)
    return k


#: Groesse eines offenen Profilbilds nach dem Dekodieren. Die Geraete schicken
#: eine Kante von 256 px, das sind als JPEG um 20 KB.
_BILD_MAX_BYTES = 280_000


def _bild_pruefen(b64: str) -> str:
    try:
        roh = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Bild ist kein Base64") from exc
    if len(roh) > _BILD_MAX_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Bild zu gross")
    if not (roh.startswith(b"\xff\xd8\xff") or roh.startswith(b"\x89PNG\r\n\x1a\n")):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "nur JPEG oder PNG")
    return b64


@router.get("/kontakte/{kontakt_id}/bild", response_model=Bild)
def bild_lesen(kontakt_id: str, me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> Bild:
    """Das Profilbild: offen als ``bild`` oder verschluesselt als ``chiffre``."""
    k = _eigener(db, me, kontakt_id)
    if not k.bild:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kein Bild")
    if sicht.bild_ist_chiffre(k.bild):
        return Bild(chiffre=k.bild)
    return Bild(bild=k.bild)


@router.put("/kontakte/{kontakt_id}/bild", response_model=KontaktAus)
def bild_setzen(
    kontakt_id: str, daten: Bild, me: Me = Depends(verify_jwt), db: Session = Depends(get_db),
) -> Kontakt:
    """Ein Bild setzen. Wie beim Kontakt: mit Tresor liegt nichts offen.

    Ein offenes Bild an einem Konto mit Tresor wird sofort versiegelt; ein
    Chiffrat ohne Tresor waere unlesbar und wird abgelehnt.
    """
    k = _eigener(db, me, kontakt_id)
    tresor = sicht.tresor_von(db, me.sub)
    if daten.chiffre is not None:
        if tresor is None:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "Kein Kontakt-Tresor: erst entsperren, dann verschluesselt speichern.")
        k.bild = chiffre_pruefen(daten.chiffre, max_laenge=600_000)
    else:
        b64 = _bild_pruefen(daten.bild or "")
        k.bild = einwerfen(tresor.einwurf_pub, {sicht.BILD_FELD: b64}) if tresor is not None else b64
    k.bild_stand = secrets.token_hex(6)
    db.commit()
    db.refresh(k)
    return k


@router.delete("/kontakte/{kontakt_id}/bild", response_model=KontaktAus)
def bild_loeschen(kontakt_id: str, me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> Kontakt:
    k = _eigener(db, me, kontakt_id)
    k.bild = None
    k.bild_stand = None
    db.commit()
    db.refresh(k)
    return k


@router.delete("/kontakte/{kontakt_id}", status_code=status.HTTP_204_NO_CONTENT)
def loeschen(kontakt_id: str, me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> Response:
    """Legt den Kontakt in den Papierkorb (30 Tage), wie in allen Saganta-Apps."""
    k = _eigener(db, me, kontakt_id)
    k.geloescht_am = jetzt()
    db.commit()
    if _hat_tage(k):
        abgleich.abgleichen(db, me)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _sammel(db: Session, me: Me, ids: list[str], *, geloescht: bool) -> list[Kontakt]:
    """Eigene Kontakte aus der Auswahl, die im gesuchten Zustand sind."""
    eindeutig = list(dict.fromkeys(ids))
    bedingung = Kontakt.geloescht_am.is_not(None) if geloescht else Kontakt.geloescht_am.is_(None)
    gefunden = {k.id: k for k in db.scalars(
        select(Kontakt).where(Kontakt.owner_sub == me.sub, Kontakt.id.in_(eindeutig), bedingung)
    ).all()}
    return [gefunden[i] for i in eindeutig if i in gefunden]


@router.post("/papierkorb/sammel", response_model=SammelErgebnis)
def sammel_loeschen(
    auswahl: Sammelauswahl, me: Me = Depends(verify_jwt), db: Session = Depends(get_db)
) -> SammelErgebnis:
    """Mehrere Kontakte in den Papierkorb, in einem Zug und mit einem Kalender-Abgleich."""
    kontakte = _sammel(db, me, auswahl.ids, geloescht=False)
    zeit = jetzt()
    for k in kontakte:
        k.geloescht_am = zeit
    db.commit()
    if any(_hat_tage(k) for k in kontakte):
        abgleich.abgleichen(db, me)
    return SammelErgebnis(ids=[k.id for k in kontakte])


@router.post("/papierkorb/sammel/wiederherstellen", response_model=SammelErgebnis)
def sammel_wiederherstellen(
    auswahl: Sammelauswahl, me: Me = Depends(verify_jwt), db: Session = Depends(get_db)
) -> SammelErgebnis:
    """Rueckweg der Sammelaktion: dieselbe Auswahl wieder aus dem Papierkorb."""
    kontakte = _sammel(db, me, auswahl.ids, geloescht=True)
    for k in kontakte:
        k.geloescht_am = None
    db.commit()
    if any(_hat_tage(k) for k in kontakte):
        abgleich.abgleichen(db, me)
    return SammelErgebnis(ids=[k.id for k in kontakte])


@router.get("/papierkorb", response_model=list[KontaktAus])
def papierkorb(me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> list[Kontakt]:
    _papierkorb_leeren(db, me)
    return list(db.scalars(
        select(Kontakt)
        .where(Kontakt.owner_sub == me.sub, Kontakt.geloescht_am.is_not(None))
        .order_by(Kontakt.geloescht_am.desc())
    ).all())


@router.post("/papierkorb/{kontakt_id}/wiederherstellen", response_model=KontaktAus)
def wiederherstellen(
    kontakt_id: str, me: Me = Depends(verify_jwt), db: Session = Depends(get_db)
) -> Kontakt:
    k = _eigener(db, me, kontakt_id, geloescht=True)
    k.geloescht_am = None
    db.commit()
    db.refresh(k)
    if _hat_tage(k):
        abgleich.abgleichen(db, me)
    return k


@router.delete("/papierkorb/{kontakt_id}", status_code=status.HTTP_204_NO_CONTENT)
def endgueltig(kontakt_id: str, me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> Response:
    k = _eigener(db, me, kontakt_id, geloescht=True)
    db.delete(k)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/orte", response_model=Orte)
def orte_liste(me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> Orte:
    """Alle Kontakte mit Wohnort, fuer die Karte. Nur Name, Adresse und Gruppe."""
    kontakte = db.scalars(
        select(Kontakt).where(Kontakt.owner_sub == me.sub, Kontakt.geloescht_am.is_(None))
        .order_by(func.lower(Kontakt.name))
    ).all()
    return Orte(
        orte=[Ort.model_validate(k) for k in kontakte if k.lat is not None and k.lon is not None],
        verschluesselt=[KontaktChiffre.model_validate(k) for k in kontakte if k.chiffre is not None],
        nicht_gefunden=sum(1 for k in kontakte if k.ort_stand == "nicht_gefunden"),
        offen=sum(1 for k in kontakte if k.adresse and k.ort_stand is None),
    )


@router.post("/orte/aufloesen", response_model=OrtFund)
def ort_aufloesen(daten: OrtAnfrage, me: Me = Depends(verify_jwt)) -> OrtFund:
    """Adresse -> Koordinate fuer einen verschluesselten Kontakt.

    Das Geraet schickt die Adresse, bekommt den Punkt und verschluesselt ihn
    mit dem Rest. Hier wird nichts gespeichert und nichts protokolliert
    (``orte.py`` loggt nur Fehlerarten); die Adresse geht genauso durchs Haus
    wie bei einer Anfrage direkt an die Adresssuche.
    """
    if not settings.adresssuche_url:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Adresssuche ist aus")
    try:
        fund = orte.aufloesen(daten.adresse)
    except orte.NichtErreichbar as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Adresssuche nicht erreichbar") from exc
    if fund is None:
        return OrtFund(gefunden=False)
    return OrtFund(gefunden=True, lat=fund.lat, lon=fund.lon, genauigkeit=fund.genauigkeit)


#: Fenster der Terminsuche, wie im Web (60 Tage zurueck, 180 nach vorn).
_TERMINE_ZURUECK_TAGE = 60
_TERMINE_VOR_TAGE = 180


@router.get("/termine", response_model=list[Fundtermin])
def termine_suchen(
    suche: str = Query(default="", max_length=100),
    me: Me = Depends(verify_jwt),
) -> list[Fundtermin]:
    """Termine zum Verknuepfen, fuer die App (das Web fragt den Kalender selbst)."""
    heute = datetime.now().date()
    von = (heute - timedelta(days=_TERMINE_ZURUECK_TAGE)).isoformat()
    bis = (heute + timedelta(days=_TERMINE_VOR_TAGE)).isoformat()
    try:
        daten = kalender.aufruf(me, "GET", "/api/events/range",
                                params={"start": von, "end": bis, "limit": 800})
    except (kalender.KalenderNichtErreichbar, httpx.HTTPStatusError) as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Kalender nicht erreichbar") from exc
    liste = daten if isinstance(daten, list) else (daten or {}).get("items") or []
    nadel = suche.strip().lower()
    treffer: list[Fundtermin] = []
    for e in liste:
        ref = str(e.get("id") or "")
        label = str(e.get("title") or e.get("titel") or "(ohne Titel)")
        if ref and (not nadel or nadel in label.lower()):
            start = e.get("start")
            treffer.append(Fundtermin(ref=ref, label=label, start=start if isinstance(start, str) else None))
    return treffer[:30]


@router.get("/verweise/termin/{ref}", response_model=list[KontaktVerweis])
def kontakte_am_termin(ref: str, me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> list[KontaktVerweis]:
    """Welche Kontakte einen Termin tragen, fuer den Kalender.

    Bei verschluesselten Kontakten nur die Kennung; den Namen zeigt erst die
    Kontakte-App, die der Kalender dafuer oeffnet.
    """
    ergebnis: list[KontaktVerweis] = []
    for k in db.scalars(select(Kontakt).where(
        Kontakt.owner_sub == me.sub, Kontakt.geloescht_am.is_(None), Kontakt.termine.is_not(None),
    )):
        if any(isinstance(t, dict) and t.get("ref") == ref for t in k.termine or []):
            privat = k.chiffre is not None
            ergebnis.append(KontaktVerweis(id=k.id, privat=privat, name="" if privat else k.name))
    return ergebnis


@router.get("/verweise/termine", response_model=dict[str, list[KontaktVerweis]])
def kontakte_an_terminen(me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> dict[str, list[KontaktVerweis]]:
    """Alle Terminverweise des Kontos in einem Aufruf, fuer die Wochenansicht.

    Nur Termine, an denen wirklich ein Kontakt haengt: die meisten Termine
    haben keinen, und der Kalender soll fuer sie nichts anzeigen und nichts
    fragen. Ein Aufruf je Ansicht statt einer je Termin. Den Abgleich mit den
    sichtbaren Terminen macht der Kalender, weil nur er weiss, ob ein Termin
    eine Serie ist (Kennung ``basis::datum``).
    """
    ergebnis: dict[str, list[KontaktVerweis]] = {}
    for k in db.scalars(select(Kontakt).where(
        Kontakt.owner_sub == me.sub, Kontakt.geloescht_am.is_(None), Kontakt.termine.is_not(None),
    ).order_by(Kontakt.id)):
        privat = k.chiffre is not None
        verweis = KontaktVerweis(id=k.id, privat=privat, name="" if privat else k.name)
        refs = {t.get("ref") for t in k.termine or [] if isinstance(t, dict)}
        for ref in sorted(r for r in refs if isinstance(r, str) and r):
            ergebnis.setdefault(ref, []).append(verweis)
    return ergebnis


@router.get("/gruppen", response_model=list[str])
def gruppen(me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> list[str]:
    return sorted(
        {g for (g,) in db.execute(
            select(Kontakt.gruppe).where(
                Kontakt.owner_sub == me.sub, Kontakt.geloescht_am.is_(None),
                Kontakt.gruppe.is_not(None),
            )
        )},
        key=str.lower,
    )


@router.get("/anstehend", response_model=list[Anstehend])
def anstehend(
    tage: int = Query(default=30, ge=1, le=366),
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> list[Anstehend]:
    """Geburtstage und Jahrestage der naechsten ``tage`` Tage, heute zuerst."""
    heute = datetime.now().date()
    ergebnis: list[Anstehend] = []
    for k in db.scalars(
        select(Kontakt).where(Kontakt.owner_sub == me.sub, Kontakt.geloescht_am.is_(None))
    ):
        for art, bezeichnung, tag in tage_von(k):
            datum = naechster(tag, heute)
            abstand = (datum - heute).days
            if abstand >= tage or datum.year < tag.year:
                continue
            ergebnis.append(Anstehend(
                kontakt_id=k.id, name=k.name, art=art, bezeichnung=bezeichnung,
                datum=datum, in_tagen=abstand, zahl=datum.year - tag.year,
            ))
    ergebnis.sort(key=lambda a: (a.in_tagen, a.name.lower()))
    return ergebnis


@router.post("/abgleich")
def abgleich_jetzt(me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> dict:
    """Schickt den Stand von Hand an den Kalender (Knopf bei einem Rueckstand)."""
    ok = abgleich.abgleichen(db, me)
    if not ok:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Kalender nicht erreichbar, wird nachgeholt")
    return {"ok": True}


@router.post("/umzug/kalender", response_model=UmzugErgebnis)
def umzug_aus_dem_kalender(me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> UmzugErgebnis:
    """Uebernimmt die Kontakte, die noch im Kalender liegen. Idempotent.

    Die Kennung bleibt dieselbe wie im Kalender: Verknuepfungen aus den
    Notizen (Typ ``kontakt``) zeigen auf diese Kennung und bleiben gueltig.
    Bereits uebernommene Kontakte (``herkunft = kalender:<id>``) werden nicht
    erneut angelegt, auch wenn sie hier inzwischen geaendert wurden.
    """
    try:
        alte = kalender.aufruf(me, "GET", "/api/contacts") or []
    except (kalender.KalenderNichtErreichbar, httpx.HTTPStatusError) as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Kalender nicht erreichbar: {exc}") from exc

    vorhanden = {h for (h,) in db.execute(
        select(Kontakt.herkunft).where(Kontakt.owner_sub == me.sub, Kontakt.herkunft.is_not(None))
    )}
    uebernommen = schon_da = 0
    for alt in alte:
        if alt.get("art") == "jahrestag":
            # Spiegelzeile eines frueheren Abgleichs, kein eigener Kontakt.
            continue
        herkunft = f"kalender:{alt['id']}"
        if herkunft in vorhanden or db.get(Kontakt, alt["id"]) is not None:
            schon_da += 1
            continue
        geburtstag = date.fromisoformat(alt["birthday"]) if alt.get("birthday") else None
        db.add(Kontakt(
            id=alt["id"], owner_sub=me.sub, name=alt["name"],
            telefon=alt.get("phone") or None, email=alt.get("email") or None,
            adresse=alt.get("address") or None, notiz=alt.get("notes") or None,
            geburtstag=geburtstag, herkunft=herkunft,
        ))
        uebernommen += 1
    tresor = sicht.tresor_von(db, me.sub)
    if tresor is not None:
        db.flush()
        sicht.bestand_versiegeln(db, me.sub, tresor.einwurf_pub)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Umzug lief gleichzeitig, bitte wiederholen") from exc
    if uebernommen:
        abgleich.abgleichen(db, me)
    log.info("kontakte.umzug", gefunden=len(alte), uebernommen=uebernommen, schon_da=schon_da)
    return UmzugErgebnis(gefunden=len(alte), uebernommen=uebernommen, schon_da=schon_da)
