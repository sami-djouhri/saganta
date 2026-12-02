"""Wer welche Notiz lesen kann: privat als Vorgabe (seit 2026-11-22).

Die Regel in einem Satz: **hat ein Konto einen Notiz-Tresor, liegt keine
Notiz ausserhalb eines gemeinsamen Notizbuchs im Klartext.** Alles, was im
Klartext ankommt und dort nicht hingehoert, wird hier sofort mit dem
oeffentlichen Einwurf-Schluessel versiegelt. Danach kann es der Dienst selbst
nicht mehr lesen.

Ohne Tresor bleibt alles wie vorher (Klartext); der Tresor entsteht beim
ersten Entsperren in Web oder App (``routes_tresor``), und mit ihm wird der
Bestand in einem Zug versiegelt.

Strenger gewinnt je Notiz: eine private Notiz darf in einem gemeinsamen Buch
liegen, eine offene ausserhalb nicht.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .krypto import einwerfen
from .models import Freigabe, Notiz, Notizbuch, NotizStand, NotizTresor, Papierkorb
from .util import jetzt, tags_lesen


def tresor_von(db: Session, sub: str) -> NotizTresor | None:
    return db.get(NotizTresor, sub)


def buch_gemeinsam(db: Session, sub: str, buch_id: int | None) -> bool:
    if buch_id is None:
        return False
    return bool(
        db.scalar(select(Notizbuch.gemeinsam).where(Notizbuch.id == buch_id, Notizbuch.owner_sub == sub))
    )


def muss_privat(db: Session, sub: str, buch_id: int | None) -> bool:
    """Darf eine Notiz in diesem Buch (oder ohne Buch) im Klartext liegen?"""
    return tresor_von(db, sub) is not None and not buch_gemeinsam(db, sub, buch_id)


def _klartext(titel: str, inhalt: str, tags: str) -> dict:
    return {"titel": titel, "inhalt": inhalt, "tags": tags_lesen(tags)}


def reste_versiegeln(db: Session, notiz: Notiz, pub: str) -> None:
    """Was an einer privat gewordenen Notiz noch im Klartext haengt.

    Fruehere Staende werden versiegelt, offene Freigaben widerrufen (sie zeigten
    live den Inhalt), Titelkopien in Freigaben geleert. Verknuepfungen tragen
    die Beschriftung des Gegenstuecks, nicht der Notiz, und bleiben.
    """
    for stand in db.scalars(
        select(NotizStand).where(NotizStand.notiz_id == notiz.id, NotizStand.owner_sub == notiz.owner_sub)
    ):
        if stand.chiffre is None:
            stand.chiffre = einwerfen(pub, _klartext(stand.titel, stand.inhalt, stand.tags))
            stand.titel, stand.inhalt, stand.tags = "", "", ""
    for f in db.scalars(
        select(Freigabe).where(Freigabe.notiz_id == notiz.id, Freigabe.owner_sub == notiz.owner_sub)
    ):
        f.notiz_titel_kopie = ""
        if f.modus == "offen" and f.widerrufen_am is None:
            f.widerrufen_am = jetzt()


def notiz_versiegeln(db: Session, notiz: Notiz, pub: str) -> None:
    """Eine Klartext-Notiz samt Resten versiegeln. Aendert ``geaendert_am`` nicht."""
    if not notiz.privat:
        notiz.chiffre = einwerfen(pub, _klartext(notiz.titel, notiz.inhalt, notiz.tags))
        notiz.titel, notiz.inhalt, notiz.tags = "", "", ""
        notiz.privat = True
    reste_versiegeln(db, notiz, pub)


def bestand_versiegeln(db: Session, sub: str, pub: str) -> int:
    """Beim Einrichten: alles ausserhalb gemeinsamer Buecher, samt Papierkorb."""
    gemeinsam = set(
        db.scalars(select(Notizbuch.id).where(Notizbuch.owner_sub == sub, Notizbuch.gemeinsam.is_(True)))
    )
    anzahl = 0
    for notiz in db.scalars(select(Notiz).where(Notiz.owner_sub == sub)):
        if notiz.notizbuch_id in gemeinsam and not notiz.privat:
            continue
        # Das ORM wuerde ``geaendert_am`` per onupdate neu setzen; die Notiz
        # hat sich fuer den Menschen aber nicht geaendert.
        vorher = notiz.geaendert_am
        notiz_versiegeln(db, notiz, pub)
        notiz.geaendert_am = vorher
        anzahl += 1
    for eintrag in db.scalars(select(Papierkorb).where(Papierkorb.owner_sub == sub)):
        papierkorb_versiegeln(eintrag, pub)
    return anzahl


def papierkorb_versiegeln(eintrag: Papierkorb, pub: str) -> None:
    import json

    d = json.loads(eintrag.daten)
    if d.get("privat"):
        return
    d["chiffre"] = einwerfen(pub, _klartext(d.get("titel", ""), d.get("inhalt", ""), d.get("tags", "")))
    d["titel"], d["inhalt"], d["tags"], d["privat"] = "", "", "", True
    eintrag.daten = json.dumps(d, ensure_ascii=False)
    eintrag.titel = ""
