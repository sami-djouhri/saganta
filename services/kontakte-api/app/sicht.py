"""Wer einen Kontakt lesen kann: nur das Geraet (seit 2026-11-22).

Die Regel in einem Satz: **hat ein Konto einen Kontakt-Tresor, liegt kein
Kontakt im Klartext.** Was im Klartext ankommt (ein aelterer Client, der
Bestand beim Einrichten), wird hier sofort mit dem oeffentlichen
Einwurf-Schluessel versiegelt. Danach kann es der Dienst selbst nicht mehr
lesen.

Ohne Tresor bleibt alles wie vorher (Klartext); der Tresor entsteht beim
ersten Entsperren in Web oder App (``routes_tresor``), und mit ihm wird der
Bestand in einem Zug versiegelt. Vorbild ist das Sichtmodell der Notizen.

Was offen bleibt, und warum:

* ``termine``: Kennung, Titel und Beginn verknuepfter Termine. Der Titel steht
  im Kalender ohnehin im Klartext, und der Kalender braucht die Kennung, um an
  einem Termin „Kontakt (privat)“ zu zeigen.
* ``spiegel``: Monat und Tag der Geburts- und Jahrestage, ohne Jahr und ohne
  Namen. Daraus macht der Kalender „Geburtstag (privat)“.
* ``herkunft``, ``geloescht_am``, Zeitstempel: Verwaltung, kein Inhalt.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from .krypto import einwerfen
from .models import Kontakt, KontaktTresor

#: Felder im Klartext eines Kontakts, so wie Web und App ihn verschluesseln.
KLARTEXT_FELDER = (
    "name", "telefon", "email", "adresse", "gruppe", "notiz",
    "geburtstag", "jahrestage", "lat", "lon", "ort_genauigkeit",
    "telefone", "emails", "adressen", "links", "beziehungen",
)

#: Was neben den Kontakt-Feldern im Chiffrat eines Profilbilds steht.
BILD_FELD = "bild"


def tresor_von(db: Session, sub: str) -> KontaktTresor | None:
    return db.get(KontaktTresor, sub)


def _md(wert: object) -> str | None:
    """``MM-TT`` aus einem Datum oder ISO-Text, sonst ``None``."""
    if isinstance(wert, date):
        return wert.strftime("%m-%d")
    if isinstance(wert, str):
        try:
            return date.fromisoformat(wert).strftime("%m-%d")
        except ValueError:
            return None
    return None


def spiegel_aus(geburtstag: object, jahrestage: list | None) -> list[dict]:
    """Was der Kalender bekommt, aus den Tagen eines Kontakts gebildet."""
    zeilen: list[dict] = []
    if (md := _md(geburtstag)) is not None:
        zeilen.append({"art": "geburtstag", "md": md})
    for j in jahrestage or []:
        datum = j.get("datum") if isinstance(j, dict) else None
        if (md := _md(datum)) is not None:
            zeilen.append({"art": "jahrestag", "md": md})
    return zeilen


def klartext_von(k: Kontakt) -> dict:
    return {
        "name": k.name,
        "telefon": k.telefon,
        "email": k.email,
        "adresse": k.adresse,
        "gruppe": k.gruppe,
        "notiz": k.notiz,
        "geburtstag": k.geburtstag.isoformat() if k.geburtstag else None,
        "jahrestage": list(k.jahrestage or []),
        "lat": k.lat,
        "lon": k.lon,
        "ort_genauigkeit": k.ort_genauigkeit,
        "telefone": list(k.telefone or []),
        "emails": list(k.emails or []),
        "adressen": list(k.adressen or []),
        "links": list(k.links or []),
        "beziehungen": list(k.beziehungen or []),
    }


def klartext_leeren(k: Kontakt) -> None:
    k.name = ""
    k.telefon = k.email = k.adresse = k.gruppe = k.notiz = None
    k.geburtstag = None
    k.jahrestage = None
    k.lat = k.lon = None
    k.ort_stand = k.ort_genauigkeit = None
    k.telefone = k.emails = k.adressen = k.links = k.beziehungen = None


def bild_ist_chiffre(bild: str | None) -> bool:
    """Ein Chiffrat ist JSON, ein offenes Bild reines Base64 (beginnt nie mit ``{``)."""
    return bool(bild) and bild.lstrip().startswith("{")


def bild_versiegeln(k: Kontakt, pub: str) -> None:
    if k.bild and not bild_ist_chiffre(k.bild):
        k.bild = einwerfen(pub, {BILD_FELD: k.bild})


def versiegeln(k: Kontakt, pub: str) -> None:
    """Einen Klartext-Kontakt versiegeln. Aendert ``geaendert_am`` nicht."""
    if k.chiffre is not None:
        return
    vorher = k.geaendert_am
    k.spiegel = spiegel_aus(k.geburtstag, k.jahrestage)
    k.chiffre = einwerfen(pub, klartext_von(k))
    klartext_leeren(k)
    bild_versiegeln(k, pub)
    # Das ORM wuerde ``geaendert_am`` per onupdate neu setzen; der Kontakt hat
    # sich fuer den Menschen aber nicht geaendert.
    k.geaendert_am = vorher


def bestand_versiegeln(db: Session, sub: str, pub: str) -> int:
    """Beim Einrichten: alle Kontakte des Kontos, samt Papierkorb."""
    anzahl = 0
    for k in db.scalars(select(Kontakt).where(Kontakt.owner_sub == sub, Kontakt.chiffre.is_(None))):
        versiegeln(k, pub)
        anzahl += 1
    return anzahl
