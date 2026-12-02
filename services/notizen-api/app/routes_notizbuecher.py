from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import Me, verify_jwt
from .db import get_db
from .aufgaben_stand import stand_fuer
from .helfer import aufgaben_zaehlen, notizbuch_aus
from .models import Notiz, Notizbuch, Verknuepfung
from .schemas import NotizbuchAn, NotizbuchAus
from .sicht import notiz_versiegeln, tresor_von

router = APIRouter()


def _projekt_setzen(db: Session, owner_sub: str, buch: Notizbuch, projekt: str | None) -> None:
    """``None`` laesst das Feld, ``""`` loest das Buch vom Projekt; je Projekt ein Buch."""
    if projekt is None:
        return
    slug = projekt.strip() or None
    if slug is not None:
        anderes = db.scalar(
            select(Notizbuch.id).where(Notizbuch.owner_sub == owner_sub, Notizbuch.projekt == slug)
        )
        if anderes is not None and anderes != buch.id:
            raise HTTPException(status.HTTP_409_CONFLICT, "Dieses Projekt hat schon ein Notizbuch.")
    buch.projekt = slug


@router.get("", response_model=list[NotizbuchAus])
def liste(
    projekt: str | None = Query(None, max_length=120, description="Nur das Buch dieses Projekts (Slug)"),
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> list[NotizbuchAus]:
    abfrage = select(Notizbuch).where(Notizbuch.owner_sub == me.sub)
    if projekt is not None:
        abfrage = abfrage.where(Notizbuch.projekt == projekt)
    buecher = db.scalars(abfrage.order_by(Notizbuch.sortierung, Notizbuch.name)).all()
    zaehler = dict(
        db.execute(
            select(Notiz.notizbuch_id, func.count())
            .where(Notiz.owner_sub == me.sub, Notiz.archiviert.is_(False))
            .group_by(Notiz.notizbuch_id)
        ).all()
    )
    # Stand der Aufgaben je Buch fuer die Ringe: ein Aufruf beim Aufgaben-Dienst
    # fuer alle Buecher, damit der Ring auch stimmt, wenn nur ein Buch geladen ist.
    refs: dict[int, list[str]] = {}
    for buch_id, ref in db.execute(
        select(Notiz.notizbuch_id, Verknuepfung.ref)
        .join(Verknuepfung, Verknuepfung.notiz_id == Notiz.id)
        .where(
            Notiz.owner_sub == me.sub,
            Notiz.archiviert.is_(False),
            Notiz.notizbuch_id.is_not(None),
            Verknuepfung.typ == "aufgabe",
        )
    ).all():
        refs.setdefault(buch_id, []).append(ref)
    stand = stand_fuer({r for rs in refs.values() for r in rs})
    return [
        notizbuch_aus(b, zaehler.get(b.id, 0), aufgaben_zaehlen(refs.get(b.id, []), stand))
        for b in buecher
    ]


@router.post("", response_model=NotizbuchAus, status_code=status.HTTP_201_CREATED)
def anlegen(
    daten: NotizbuchAn,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> NotizbuchAus:
    buch = Notizbuch(
        owner_sub=me.sub,
        name=daten.name.strip(),
        farbe=daten.farbe,
        sortierung=daten.sortierung,
        gemeinsam=bool(daten.gemeinsam),
    )
    _projekt_setzen(db, me.sub, buch, daten.projekt)
    db.add(buch)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Ein Notizbuch mit diesem Namen existiert bereits."
        ) from None
    db.refresh(buch)
    return notizbuch_aus(buch)


@router.put("/{buch_id}", response_model=NotizbuchAus)
def aendern(
    buch_id: int,
    daten: NotizbuchAn,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> NotizbuchAus:
    buch = db.scalar(
        select(Notizbuch).where(Notizbuch.id == buch_id, Notizbuch.owner_sub == me.sub)
    )
    if buch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notizbuch nicht gefunden")
    buch.name = daten.name.strip()
    buch.farbe = daten.farbe
    buch.sortierung = daten.sortierung
    _projekt_setzen(db, me.sub, buch, daten.projekt)
    if daten.gemeinsam is not None and daten.gemeinsam != buch.gemeinsam:
        buch.gemeinsam = daten.gemeinsam
        tresor = tresor_von(db, me.sub)
        if not daten.gemeinsam and tresor is not None:
            # Nicht mehr gemeinsam: was darin offen lag, wird privat. Umgekehrt
            # bleibt jede private Notiz privat (strenger gewinnt je Notiz).
            for notiz in db.scalars(
                select(Notiz).where(Notiz.owner_sub == me.sub, Notiz.notizbuch_id == buch.id)
            ):
                vorher = notiz.geaendert_am
                notiz_versiegeln(db, notiz, tresor.einwurf_pub)
                notiz.geaendert_am = vorher
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Ein Notizbuch mit diesem Namen existiert bereits."
        ) from None
    db.refresh(buch)
    return notizbuch_aus(buch)


@router.delete("/{buch_id}", status_code=status.HTTP_204_NO_CONTENT)
def loeschen(
    buch_id: int,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> None:
    """Notizbuch entfernen, die Notizen darin bleiben.

    Ein Ordner ist eine Einsortierung, kein Behaelter: wer ihn wegraeumt, will
    Ordnung aendern und nicht Inhalte verlieren. Die Notizen landen wieder in
    „Ohne Notizbuch" (Fremdschluessel steht auf SET NULL).
    """
    buch = db.scalar(
        select(Notizbuch).where(Notizbuch.id == buch_id, Notizbuch.owner_sub == me.sub)
    )
    if buch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notizbuch nicht gefunden")
    tresor = tresor_von(db, me.sub)
    if buch.gemeinsam and tresor is not None:
        # Die Notizen fallen nach „Ohne Notizbuch“, und dort ist alles privat.
        for notiz in db.scalars(
            select(Notiz).where(Notiz.owner_sub == me.sub, Notiz.notizbuch_id == buch.id)
        ):
            vorher = notiz.geaendert_am
            notiz_versiegeln(db, notiz, tresor.einwurf_pub)
            notiz.geaendert_am = vorher
    db.delete(buch)
    db.commit()
