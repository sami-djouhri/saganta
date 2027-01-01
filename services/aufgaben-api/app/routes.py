"""Die Routen des Aufgaben-Dienstes.

Jede Abfrage an `aufgaben` filtert auf ``owner_sub``. Es gibt keinen Pfad ohne
diesen Filter; eine fremde Kennung ergibt 404, nicht 403, damit sich ihr
Vorhandensein nicht erraten laesst.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import belegung, energie, kalender, notizen, projekte
from .auth import Me, verify_jwt
from .db import get_db
from saganta_dienst import papierkorb as korb

from .models import Aufgabe, Liste, ListenAngelegt, Papierkorb, neue_id
from .schemas import (
    BERLIN,
    AufgabeAenderung,
    AufgabeAus,
    AufgabeNeu,
    Kapazitaet,
    ListeAenderung,
    ListeAus,
    ListeNeu,
    TAGESZEITEN,
    Plan,
    PlanAnfrage,
    PlanVorschlag,
    PlanZurueck,
    StandAnfrage,
    StandEintrag,
    TagAus,
    Verschieben,
    Ziel,
    ZielAenderung,
    ZielNeu,
    berlin_naiv,
    PapierkorbAus,
)

router = APIRouter()

#: So viele Erledigte liefert eine Abfrage hoechstens, die juengsten zuerst.
MAX_ERLEDIGTE = 100

#: Der Planer rechnet Energie englisch (Todo-Schema des Kalenders).
_ENERGIE_ENGLISCH = {"niedrig": "low", "mittel": "medium", "hoch": "high"}


def _berlin_jetzt() -> datetime:
    return datetime.now(BERLIN).replace(tzinfo=None)


STARTLISTEN = (
    ("Privat", False),
    ("Haushalt", False),
    ("Gesundheit", True),
)


def _unzulaessig(text: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, text)


def _bezug_pruefen(db: Session, me: Me, aufgabe: Aufgabe) -> None:
    """Was ueber das einzelne Feld hinausgeht, nach dem Setzen aller Felder.

    Erst danach, weil ein PUT Projekt leeren und Liste setzen in einem
    Aufruf darf; Feld fuer Feld geprueft waere das ein Fehler.
    """
    if aufgabe.projekt and aufgabe.liste_id:
        raise _unzulaessig("Eine Aufgabe gehoert zu einem Projekt oder einer Liste, nicht zu beiden")
    if aufgabe.weitere_projekte:
        # Doppelte und das Zuhause selbst fallen weg, die Reihenfolge bleibt.
        weitere = [s for s in dict.fromkeys(aufgabe.weitere_projekte) if s != aufgabe.projekt]
        aufgabe.weitere_projekte = weitere or None
    if aufgabe.liste_id and db.execute(
        select(Liste.id).where(Liste.id == aufgabe.liste_id, Liste.owner_sub == me.sub)
    ).first() is None:
        raise _unzulaessig("Liste nicht gefunden")
    if aufgabe.wartet_auf_id:
        if aufgabe.wartet_auf_id == aufgabe.id:
            raise _unzulaessig("Eine Aufgabe kann nicht auf sich selbst warten")
        if db.execute(
            select(Aufgabe.id).where(Aufgabe.id == aufgabe.wartet_auf_id, Aufgabe.owner_sub == me.sub)
        ).first() is None:
            raise _unzulaessig("Aufgabe, auf die gewartet wird, nicht gefunden")
    if aufgabe.wo != "ort":
        aufgabe.ort_name = None
    elif not aufgabe.ort_name:
        raise _unzulaessig("Ein bestimmter Ort braucht einen Namen")
    if aufgabe.start and aufgabe.ende and aufgabe.ende <= aufgabe.start:
        raise _unzulaessig("Ende liegt nicht nach dem Start")


def _tag_zur_zeit(aufgabe: Aufgabe, gesetzt: set[str]) -> None:
    """Plantag und Uhrzeit sagen dasselbe, sonst wertet jeder Leser anders.

    Die Oberflaeche nahm ``tag`` oder ``start``, der Planer nur ``start.date()``;
    ein PUT, der beides verschieden setzte, ergab zwei Wahrheiten. Wer eine Zeit
    setzt, setzt damit den Tag. Wer allein einen anderen Tag setzt, meint
    verschieben: die Zeit galt fuer den alten Tag und faellt weg (wie
    ``/verschieben`` und die Web-App).
    """
    if aufgabe.start is None:
        return
    if "tag" in gesetzt and "start" not in gesetzt and aufgabe.tag != aufgabe.start.date():
        aufgabe.start = None
        aufgabe.ende = None
    else:
        aufgabe.tag = aufgabe.start.date()


def _wartende(db: Session, me: Me, aufgaben: list[Aufgabe], stichtag: date) -> set[str]:
    """Kennungen der Aufgaben, die am Stichtag noch warten.

    Ein Datum gewinnt: bis dahin wartet sie, danach nicht mehr, auch wenn ein
    Grund dabei steht (der erklaert dann nur). Ohne Datum wartet sie, solange
    die genannte Aufgabe offen ist; ist die geloescht, wartet sie nicht. Ein
    Grund allein wartet, bis jemand ihn leert (so kommen die blockierten
    Punkte aus dem ProjectDeck an).
    """
    auf = {a.wartet_auf_id for a in aufgaben if a.wartet_auf_id and not a.wartet_bis}
    offen_auf = set(db.execute(
        select(Aufgabe.id).where(
            Aufgabe.owner_sub == me.sub, Aufgabe.id.in_(auf), Aufgabe.erledigt.is_(False))
    ).scalars()) if auf else set()
    wartend = set()
    for a in aufgaben:
        if a.wartet_bis:
            if a.wartet_bis > stichtag:
                wartend.add(a.id)
        elif a.wartet_auf_id:
            if a.wartet_auf_id in offen_auf:
                wartend.add(a.id)
        elif a.wartet_grund:
            wartend.add(a.id)
    return wartend


def _mit_wartet(db: Session, me: Me, aufgaben: list[Aufgabe]) -> list[Aufgabe]:
    wartend = _wartende(db, me, aufgaben, _berlin_jetzt().date())
    for a in aufgaben:
        a.wartet = a.id in wartend
    return aufgaben


def _hole(db: Session, me: Me, aufgabe_id: str) -> Aufgabe:
    aufgabe = db.execute(
        select(Aufgabe).where(Aufgabe.id == aufgabe_id, Aufgabe.owner_sub == me.sub)
    ).scalar_one_or_none()
    if aufgabe is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aufgabe nicht gefunden")
    return aufgabe


# --- Aufgaben ------------------------------------------------------------


@router.get("/aufgaben", response_model=list[AufgabeAus])
def liste(
    erledigte: bool = Query(False, description="statt der offenen die zuletzt erledigten"),
    projekt: str | None = Query(
        None, max_length=4000,
        description="nur die dieser Projekte (Slug, mehrere mit Komma); trifft Zuhause und weitere Projekte"),
    liste_id: str | None = Query(None, max_length=36, description="nur die einer Liste"),
    herkunft: str | None = Query(
        None, max_length=64, description="genau diese Herkunft, offen oder erledigt (fuer den Umzug)"),
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> list[Aufgabe]:
    abfrage = select(Aufgabe).where(Aufgabe.owner_sub == me.sub)
    if herkunft is not None:
        abfrage = abfrage.where(Aufgabe.herkunft == herkunft)
        return _mit_wartet(db, me, list(db.execute(abfrage).scalars()))
    abfrage = abfrage.where(Aufgabe.erledigt == erledigte)
    slugs = {s for s in (projekt or "").split(",") if s} if projekt is not None else None
    if slugs is not None:
        # Weitere Projekte liegen als JSON-Liste: die Vorauswahl nimmt alle mit
        # einer solchen Liste mit, der genaue Abgleich folgt unten in Python.
        abfrage = abfrage.where(Aufgabe.projekt.in_(slugs) | Aufgabe.weitere_projekte.is_not(None))
    if liste_id is not None:
        abfrage = abfrage.where(Aufgabe.liste_id == liste_id)
    if erledigte:
        abfrage = abfrage.order_by(Aufgabe.erledigt_am.desc())
        if slugs is None:
            abfrage = abfrage.limit(MAX_ERLEDIGTE)
    else:
        abfrage = abfrage.order_by(Aufgabe.erstellt_am)
    treffer = list(db.execute(abfrage).scalars())
    if slugs is not None:
        treffer = [a for a in treffer
                   if a.projekt in slugs or slugs.intersection(a.weitere_projekte or [])]
    if erledigte:
        treffer = treffer[:MAX_ERLEDIGTE]
    return _mit_wartet(db, me, treffer)


@router.post("/aufgaben/stand", response_model=list[StandEintrag])
def stand(
    anfrage: StandAnfrage,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> list[StandEintrag]:
    """Erledigt oder offen, je Kennung, offene wie erledigte.

    Fuer die Notizen: eine Notiz zeigt den Stand ihrer verknuepften Aufgaben,
    ohne jede einzeln abzurufen. Unbekannte und fremde Kennungen fehlen in der
    Antwort; die Gegenseite liest das als „gibt es nicht mehr“ (geloescht oder
    im Papierkorb).
    """
    ids = {i for i in anfrage.ids if i}
    if not ids:
        return []
    zeilen = db.execute(
        select(Aufgabe.id, Aufgabe.titel, Aufgabe.erledigt, Aufgabe.faellig)
        .where(Aufgabe.owner_sub == me.sub, Aufgabe.id.in_(ids))
    ).all()
    return [StandEintrag(id=z.id, titel=z.titel, erledigt=z.erledigt, faellig=z.faellig) for z in zeilen]


#: So viele Tage umfasst eine Zeitraum-Abfrage hoechstens: das Bootstrap-Fenster der
#: Kalender-App (bis 120 Tage, `kalender-bff` routes_mobile) passt hinein.
MAX_ZEITRAUM_TAGE = 121


@router.get("/aufgaben/zeitraum", response_model=list[AufgabeAus])
def zeitraum(
    von: date = Query(..., description="erster Tag"),
    bis: date = Query(..., description="letzter Tag, eingeschlossen"),
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> list[Aufgabe]:
    """Offene Aufgaben, die in diesem Zeitraum liegen, fuer den Kalender.

    Zwei Arten: mit geplanter Zeit (``start`` im Zeitraum) und mit Plantag
    ohne Zeit (``tag`` im Zeitraum). Eine Frist allein ist kein Plan und
    kommt nicht mit, sonst stuende jede Mahnung als Termin im Kalender.
    """
    if bis < von:
        raise _unzulaessig("bis liegt vor von")
    if (bis - von).days >= MAX_ZEITRAUM_TAGE:
        raise _unzulaessig(f"hoechstens {MAX_ZEITRAUM_TAGE} Tage")
    anfang = datetime.combine(von, datetime.min.time())
    schluss = datetime.combine(bis + timedelta(days=1), datetime.min.time())
    abfrage = select(Aufgabe).where(
        Aufgabe.owner_sub == me.sub,
        Aufgabe.erledigt.is_(False),
        ((Aufgabe.start >= anfang) & (Aufgabe.start < schluss))
        | (Aufgabe.start.is_(None) & (Aufgabe.tag >= von) & (Aufgabe.tag <= bis)),
    ).order_by(Aufgabe.start, Aufgabe.tag, Aufgabe.erstellt_am)
    return _mit_wartet(db, me, list(db.execute(abfrage).scalars()))


_ZAEHLFELDER = ("offen", "erledigt", "hoch", "ueberfaellig", "erledigt_7")


def _zaehlzeilen(db: Session, me: Me) -> list[tuple]:
    return db.execute(
        select(Aufgabe.projekt, Aufgabe.weitere_projekte, Aufgabe.erledigt, Aufgabe.prioritaet,
               Aufgabe.faellig, Aufgabe.erledigt_am)
        .where(Aufgabe.owner_sub == me.sub,
               Aufgabe.projekt.is_not(None) | Aufgabe.weitere_projekte.is_not(None))
    ).all()


def _leer(mit_datum: bool = False) -> dict:
    leer: dict = dict.fromkeys(_ZAEHLFELDER, 0)
    if mit_datum:
        leer["zuletzt_erledigt"] = None
    return leer


def _zaehlen(zeilen: list[tuple], gruppen_von, mit_datum: bool = False) -> dict[str, dict]:
    """Zaehlt jede Aufgabe einmal je Gruppe, in der eines ihrer Projekte liegt.

    ``gruppen_von(slugs)`` nennt zu den Projekten einer Aufgabe (Zuhause plus
    ``weitere_projekte``) die Gruppen, in die sie faellt. Als Menge, damit eine
    Aufgabe in Eltern und Kind derselben Gruppe nicht doppelt zaehlt.
    ``mit_datum`` setzt ``zuletzt_erledigt`` (Tag der juengsten Erledigung,
    ISO, sonst None): das ProjectDeck rechnet daraus „zuletzt bewegt“, das
    vorher nur Logbuch-Eintraege kannte.
    """
    heute = _berlin_jetzt().date()
    seit = _berlin_jetzt() - timedelta(days=7)
    ergebnis: dict[str, dict] = {}
    for projekt, weitere, erledigt, prioritaet, faellig, erledigt_am in zeilen:
        slugs = ({projekt} if projekt else set()) | set(weitere or [])
        for gruppe in gruppen_von(slugs):
            eintrag = ergebnis.setdefault(gruppe, _leer(mit_datum))
            if erledigt:
                eintrag["erledigt"] += 1
                if erledigt_am is not None and erledigt_am >= seit:
                    eintrag["erledigt_7"] += 1
                if mit_datum and erledigt_am is not None:
                    tag = erledigt_am.date().isoformat()
                    if eintrag["zuletzt_erledigt"] is None or tag > eintrag["zuletzt_erledigt"]:
                        eintrag["zuletzt_erledigt"] = tag
                continue
            eintrag["offen"] += 1
            if prioritaet == "hoch":
                eintrag["hoch"] += 1
            if faellig is not None and faellig < heute:
                eintrag["ueberfaellig"] += 1
    return ergebnis


@router.get("/projekte/zaehlung")
def projekte_zaehlung(me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> dict[str, dict[str, int]]:
    """Stand je Projekt-Slug, fuer die Uebersicht im ProjectDeck.

    ``offen`` und ``erledigt`` zaehlen alle, ``hoch`` die offenen mit Prioritaet
    hoch (die Projektliste sortiert danach), ``ueberfaellig`` die offenen mit
    Frist vor heute, ``erledigt_7`` die in den letzten sieben Tagen erledigten.
    Die beiden letzten sagen, ob ein Projekt lebt oder liegt (ZIELBILD 108).
    Eine Aufgabe zaehlt bei ihrem Zuhause und bei jedem ihrer
    ``weitere_projekte``, wie in der Akte. Summen ueber mehrere Slugs bitte
    ueber ``POST /projekte/zaehlung/gruppen``, sonst zaehlt sie doppelt.
    """
    return _zaehlen(_zaehlzeilen(db, me), lambda slugs: slugs)


@router.post("/projekte/zaehlung/gruppen")
def projekte_zaehlung_gruppen(
    gruppen: dict[str, list[str]], me: Me = Depends(verify_jwt), db: Session = Depends(get_db),
) -> dict[str, dict]:
    """Stand je Gruppe von Slugs (etwa ein Teilbaum), jede Aufgabe einmal je Gruppe.

    Rumpf ``{"<name>": ["slug", ...]}``. Gruppen ohne Aufgabe stehen mit
    Nullen in der Antwort, damit der Aufrufer „keine“ von „fehlt“ trennen kann.
    Dazu ``zuletzt_erledigt`` (ISO-Tag oder None), nur hier, nicht in
    ``GET /projekte/zaehlung``.
    """
    if len(gruppen) > 500 or any(len(v) > 500 for v in gruppen.values()):
        raise _unzulaessig("hoechstens 500 Gruppen mit je 500 Slugs")
    je_slug: dict[str, set[str]] = {}
    for name, slugs in gruppen.items():
        for slug in slugs:
            je_slug.setdefault(slug, set()).add(name)
    ergebnis = _zaehlen(_zaehlzeilen(db, me),
                        lambda slugs: set().union(*(je_slug.get(s, set()) for s in slugs)),
                        mit_datum=True)
    return {name: ergebnis.get(name, _leer(True)) for name in gruppen}


@router.post("/projekte/{slug}/loesen")
def projekt_loesen(slug: str, me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> dict[str, int]:
    """Das Projekt wird geloescht: seine Aufgaben stehen danach unter „Nicht zugeordnet".

    Aufgerufen vom ProjectDeck VOR dem Loeschen. Ein frei gewordener Slug
    wird wieder vergeben, und ohne diesen Schritt erbte ein neues Projekt
    gleichen Namens die Aufgaben des alten. Geloescht wird hier nichts.
    """
    ergebnis = db.execute(
        update(Aufgabe)
        .where(Aufgabe.owner_sub == me.sub, Aufgabe.projekt == slug)
        .values(projekt=None)
    )
    geloest = ergebnis.rowcount
    for aufgabe in db.execute(select(Aufgabe).where(
            Aufgabe.owner_sub == me.sub, Aufgabe.weitere_projekte.is_not(None))).scalars():
        if slug in (aufgabe.weitere_projekte or []):
            aufgabe.weitere_projekte = [s for s in aufgabe.weitere_projekte if s != slug] or None
            geloest += 1
    db.commit()
    return {"geloest": geloest}


@router.post("/aufgaben", response_model=AufgabeAus, status_code=status.HTTP_201_CREATED)
def anlegen(
    daten: AufgabeNeu,
    hintergrund: BackgroundTasks,
    antwort: Response,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> Aufgabe:
    # Derselbe Anlege-Auftrag ein zweites Mal (Antwort abgerissen, die
    # Warteschlange schickt nochmal): die schon angelegte Aufgabe zurueck, 200.
    if daten.anlege_schluessel and (schon := _mit_schluessel(db, me, daten.anlege_schluessel)):
        antwort.status_code = status.HTTP_200_OK
        return _mit_wartet(db, me, [schon])[0]
    felder = daten.model_dump(exclude={"zeitfenster", "unteraufgaben"})
    if daten.zeitfenster is not None:
        felder["zeitfenster"] = [f.model_dump() for f in daten.zeitfenster]
    if daten.unteraufgaben is not None:
        felder["unteraufgaben"] = [u.model_dump() for u in daten.unteraufgaben]
    felder["start"] = berlin_naiv(felder["start"])
    felder["ende"] = berlin_naiv(felder["ende"])
    if felder["erledigt_am"] is not None:
        felder["erledigt"] = True
        felder["erledigt_am"] = berlin_naiv(felder["erledigt_am"])
    if daten.herkunft and db.execute(
        select(Aufgabe.id).where(Aufgabe.owner_sub == me.sub, Aufgabe.herkunft == daten.herkunft)
    ).first() is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Aufgabe mit dieser Herkunft gibt es schon")
    aufgabe = Aufgabe(owner_sub=me.sub, **felder)
    aufgabe.id = aufgabe.id or neue_id()
    _tag_zur_zeit(aufgabe, daten.model_fields_set)
    _bezug_pruefen(db, me, aufgabe)
    db.add(aufgabe)
    try:
        db.commit()
    except IntegrityError:
        # Zwei gleiche Auftraege zugleich: der zweite trifft den Index.
        db.rollback()
        schon = daten.anlege_schluessel and _mit_schluessel(db, me, daten.anlege_schluessel)
        if not schon:
            raise
        antwort.status_code = status.HTTP_200_OK
        return _mit_wartet(db, me, [schon])[0]
    db.refresh(aufgabe)
    belegung.melden(hintergrund, db, me, zeit=aufgabe.start is not None,
                    frist=aufgabe.faellig is not None)
    return _mit_wartet(db, me, [aufgabe])[0]


def _mit_schluessel(db: Session, me: Me, schluessel: str) -> Aufgabe | None:
    return db.execute(
        select(Aufgabe).where(Aufgabe.owner_sub == me.sub, Aufgabe.anlege_schluessel == schluessel)
    ).scalar_one_or_none()


@router.get("/aufgaben/{aufgabe_id}", response_model=AufgabeAus)
def eine(aufgabe_id: str, me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> Aufgabe:
    return _mit_wartet(db, me, [_hole(db, me, aufgabe_id)])[0]


@router.put("/aufgaben/{aufgabe_id}", response_model=AufgabeAus)
def aendern(
    aufgabe_id: str,
    daten: AufgabeAenderung,
    hintergrund: BackgroundTasks,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> Aufgabe:
    """Nur, was geschickt wurde. ``null`` leert ein Feld, Weglassen laesst es stehen."""
    aufgabe = _hole(db, me, aufgabe_id)
    hatte_zeit = aufgabe.start is not None
    hatte_frist = aufgabe.faellig is not None
    for feld in daten.model_fields_set:
        wert = getattr(daten, feld)
        if feld == "titel" and wert is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Titel darf nicht leer sein")
        if feld == "prioritaet" and wert is None:
            wert = "mittel"
        if feld in ("start", "ende"):
            wert = berlin_naiv(wert)
        if feld == "zeitfenster" and wert is not None:
            wert = [f.model_dump() for f in daten.zeitfenster]
        if feld == "unteraufgaben" and wert is not None:
            wert = [u.model_dump() for u in daten.unteraufgaben]
        setattr(aufgabe, feld, wert)
    # Wer nur das eine setzt, meint „dorthin verschieben": die Android-App
    # schickt beim Sammel-Setzen allein `projekt`. Ohne das antwortete eine
    # Aufgabe aus einer Liste mit 422, und der Offline-Puffer der App bliebe
    # daran haengen. Beide zugleich geschickt bleibt ein Fehler.
    gesetzt = daten.model_fields_set
    if aufgabe.projekt and "projekt" in gesetzt and "liste_id" not in gesetzt:
        aufgabe.liste_id = None
    if aufgabe.liste_id and "liste_id" in gesetzt and "projekt" not in gesetzt:
        aufgabe.projekt = None
    _tag_zur_zeit(aufgabe, gesetzt)
    _bezug_pruefen(db, me, aufgabe)
    db.commit()
    db.refresh(aufgabe)
    belegung.melden(hintergrund, db, me, zeit=hatte_zeit or aufgabe.start is not None,
                    frist=hatte_frist or aufgabe.faellig is not None)
    return _mit_wartet(db, me, [aufgabe])[0]


def _folge_herkunft(aufgabe: Aufgabe) -> str:
    return f"turnus:{aufgabe.id}"


def _folgeaufgabe(db: Session, me: Me, aufgabe: Aufgabe) -> None:
    """Turnus ab Erledigung: die naechste Runde, faellig ``turnus_tage`` nach heute.

    Mitgenommen wird, was die Sache beschreibt (Titel, Ort, Zuordnung, Dauer);
    nicht, was zur alten Runde gehoerte (Tag, Termin, geplante Zeit, Warten,
    Verschiebezaehler). Die Checkliste beginnt wieder unabgehakt. Die
    Herkunft ``turnus:<id>`` traegt den eindeutigen Index: ein zweites Abhaken
    nach „wieder offen" legt keine zweite Folgeaufgabe an, wenn die erste
    schon bearbeitet wurde und deshalb stehen blieb.
    """
    if not aufgabe.turnus_tage:
        return
    herkunft = _folge_herkunft(aufgabe)
    if db.execute(
        select(Aufgabe.id).where(Aufgabe.owner_sub == me.sub, Aufgabe.herkunft == herkunft)
    ).first() is not None:
        return
    unter = aufgabe.unteraufgaben
    db.add(Aufgabe(
        owner_sub=me.sub,
        titel=aufgabe.titel,
        notiz=aufgabe.notiz,
        prioritaet=aufgabe.prioritaet,
        faellig=aufgabe.erledigt_am.date() + timedelta(days=aufgabe.turnus_tage),
        dauer_min=aufgabe.dauer_min,
        energie=aufgabe.energie,
        projekt=aufgabe.projekt,
        liste_id=aufgabe.liste_id,
        wo=aufgabe.wo,
        ort_name=aufgabe.ort_name,
        zeitfenster=aufgabe.zeitfenster,
        unteraufgaben=[{**u, "erledigt": False} for u in unter] if unter else unter,
        tageszeit=aufgabe.tageszeit,
        turnus_tage=aufgabe.turnus_tage,
        herkunft=herkunft,
    ))


def _folgeaufgabe_zuruecknehmen(db: Session, me: Me, aufgabe: Aufgabe) -> None:
    """„Wieder offen" nimmt die Folgeaufgabe zurueck, solange niemand sie anfasste.

    Unberuehrt heisst: offen und seit dem Anlegen nicht geaendert. Eine
    bearbeitete Folgeaufgabe bleibt stehen, sonst ginge eine Eingabe verloren.
    """
    folge = db.execute(
        select(Aufgabe).where(Aufgabe.owner_sub == me.sub, Aufgabe.herkunft == _folge_herkunft(aufgabe))
    ).scalar_one_or_none()
    if folge is None or folge.erledigt:
        return
    if folge.revision is not None:
        # Jede Bearbeitung zaehlt, auch eine binnen zwei Sekunden nach dem
        # Anlegen (die Zeitregel unten liess sie durch und loeschte sie).
        if folge.revision == 0:
            db.delete(folge)
        return
    angelegt, geaendert = folge.erstellt_am, folge.geaendert_am
    if angelegt is not None and geaendert is not None:
        if angelegt.tzinfo is None or geaendert.tzinfo is None:
            angelegt, geaendert = angelegt.replace(tzinfo=None), geaendert.replace(tzinfo=None)
        if abs((geaendert - angelegt).total_seconds()) > 2:
            return
    db.delete(folge)


@router.post("/aufgaben/{aufgabe_id}/erledigt", response_model=AufgabeAus)
def abhaken(
    aufgabe_id: str,
    hintergrund: BackgroundTasks,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> Aufgabe:
    aufgabe = _hole(db, me, aufgabe_id)
    # Ein zweites Abhaken (Warteschlange nach Netzabriss) laesst den Zeitpunkt stehen.
    # Bedingtes UPDATE statt Lesen-dann-Schreiben: zwei gleichzeitige Abhaken
    # lasen beide „offen", beide legten die Folgerunde an, der zweite scheiterte
    # am Herkunft-Index (500). Nur wer die Zeile wirklich umschaltet, macht weiter.
    if not aufgabe.erledigt:
        umgeschaltet = db.execute(
            update(Aufgabe)
            .where(Aufgabe.id == aufgabe.id, Aufgabe.owner_sub == me.sub, Aufgabe.erledigt.is_(False))
            .values(erledigt=True, erledigt_am=_berlin_jetzt())
            .execution_options(synchronize_session=False)
        ).rowcount == 1
        db.refresh(aufgabe)
        if not umgeschaltet:
            db.commit()
            return _mit_wartet(db, me, [aufgabe])[0]
        _folgeaufgabe(db, me, aufgabe)
        db.commit()
        db.refresh(aufgabe)
        # Frist auch, wenn eine Folgeaufgabe (Turnus) eine neue mitbringt.
        belegung.melden(hintergrund, db, me, zeit=aufgabe.start is not None,
                        frist=aufgabe.faellig is not None)
        notizen.erledigt_vormerken(hintergrund, me, aufgabe.id)
    return _mit_wartet(db, me, [aufgabe])[0]


@router.post("/aufgaben/{aufgabe_id}/offen", response_model=AufgabeAus)
def aufmachen(
    aufgabe_id: str,
    hintergrund: BackgroundTasks,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> Aufgabe:
    aufgabe = _hole(db, me, aufgabe_id)
    if aufgabe.erledigt:
        _folgeaufgabe_zuruecknehmen(db, me, aufgabe)
    aufgabe.erledigt = False
    aufgabe.erledigt_am = None
    db.commit()
    db.refresh(aufgabe)
    belegung.melden(hintergrund, db, me, zeit=aufgabe.start is not None,
                    frist=aufgabe.faellig is not None)
    return _mit_wartet(db, me, [aufgabe])[0]


@router.post("/aufgaben/{aufgabe_id}/verschieben", response_model=AufgabeAus)
def verschieben(
    aufgabe_id: str,
    daten: Verschieben,
    hintergrund: BackgroundTasks,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> Aufgabe:
    """An einen anderen Tag oder zurueck in den Vorrat, und der Zaehler waechst.

    Die geplante Zeit faellt dabei weg: sie galt fuer den alten Tag. Die Frist
    bleibt, sie ist ein Versprechen nach aussen und kein Arbeitsplan.
    """
    aufgabe = _hole(db, me, aufgabe_id)
    hatte_zeit = aufgabe.start is not None
    aufgabe.tag = daten.tag
    aufgabe.start = None
    aufgabe.ende = None
    aufgabe.verschoben = (aufgabe.verschoben or 0) + 1
    db.commit()
    db.refresh(aufgabe)
    belegung.melden(hintergrund, db, me, zeit=hatte_zeit, frist=False)
    return _mit_wartet(db, me, [aufgabe])[0]


@router.delete("/aufgaben/{aufgabe_id}", status_code=status.HTTP_204_NO_CONTENT)
def loeschen(
    aufgabe_id: str,
    hintergrund: BackgroundTasks,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> Response:
    aufgabe = _hole(db, me, aufgabe_id)
    hatte_zeit = aufgabe.start is not None
    hatte_frist = aufgabe.faellig is not None
    wartende = list(db.scalars(
        select(Aufgabe.id).where(Aufgabe.owner_sub == me.sub, Aufgabe.wartet_auf_id == aufgabe_id)
    ))
    korb.ablegen(db, Papierkorb, owner_sub=me.sub, art="aufgabe", alte_id=aufgabe.id,
                 titel=aufgabe.titel, daten={"zeile": korb.zeile_als_dict(aufgabe), "wartende": wartende})
    db.delete(aufgabe)
    # Wer auf sie wartete, wartet auf nichts mehr; ohne das stuende eine
    # Kennung im Feld, die keine Oberflaeche aufloesen kann. Beim Zurueckholen
    # wartet er wieder.
    db.execute(
        update(Aufgabe)
        .where(Aufgabe.owner_sub == me.sub, Aufgabe.wartet_auf_id == aufgabe_id)
        .values(wartet_auf_id=None)
    )
    db.commit()
    belegung.melden(hintergrund, db, me, zeit=hatte_zeit, frist=hatte_frist)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Listen ---------------------------------------------------------------


def _startlisten(db: Session, me: Me) -> None:
    """Beim ersten Abruf je Konto die Startlisten, danach nie wieder."""
    if db.get(ListenAngelegt, me.sub) is not None:
        return
    for i, (name, vertraulich) in enumerate(STARTLISTEN):
        db.add(Liste(owner_sub=me.sub, name=name, position=i, vertraulich=vertraulich))
    db.add(ListenAngelegt(owner_sub=me.sub))
    try:
        db.commit()
    except IntegrityError:
        # Zwei erste Abrufe zugleich (App und Web beim ersten Start): der andere
        # hat die Startlisten schon angelegt, sein ListenAngelegt gewinnt, und
        # dieser Versuch faellt samt seinen Listen zurueck. Kein 500.
        db.rollback()
        if db.get(ListenAngelegt, me.sub) is None:
            raise



def _korb_eintrag(db: Session, me: Me, eintrag_id: int) -> Papierkorb:
    eintrag = db.execute(
        select(Papierkorb).where(Papierkorb.id == eintrag_id, Papierkorb.owner_sub == me.sub)
    ).scalar_one_or_none()
    if eintrag is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht im Papierkorb")
    return eintrag


@router.get("/papierkorb", response_model=list[PapierkorbAus])
def papierkorb_liste(me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> list[PapierkorbAus]:
    """Geloeschte Aufgaben der letzten 30 Tage, juengste zuerst."""
    zeilen = db.scalars(
        select(Papierkorb).where(Papierkorb.owner_sub == me.sub).order_by(Papierkorb.geloescht_am.desc())
    ).all()
    return [
        PapierkorbAus(id=z.id, art=z.art, alte_id=z.alte_id, titel=z.titel,
                      geloescht_am=z.geloescht_am, endgueltig_am=korb.frist_ende(z))
        for z in zeilen
    ]


@router.post("/papierkorb/{eintrag_id}/wiederherstellen", response_model=AufgabeAus)
def papierkorb_wiederherstellen(
    eintrag_id: int,
    hintergrund: BackgroundTasks,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> Aufgabe:
    eintrag = _korb_eintrag(db, me, eintrag_id)
    daten = korb.daten_von(eintrag)
    zeile = dict(daten.get("zeile") or {})
    if zeile.get("owner_sub") != me.sub:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht im Papierkorb")
    if db.get(Aufgabe, zeile.get("id")) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Eine Aufgabe mit dieser Kennung gibt es schon")
    # Liste inzwischen aufgeloest: ohne Liste zurueck, statt auf eine tote Kennung zu zeigen.
    if zeile.get("liste_id") and db.execute(
        select(Liste.id).where(Liste.id == zeile["liste_id"], Liste.owner_sub == me.sub)
    ).first() is None:
        zeile["liste_id"] = None
    # Herkunft ist eindeutig; wurde dieselbe inzwischen neu angelegt, faellt sie hier weg.
    if zeile.get("herkunft") and db.execute(
        select(Aufgabe.id).where(Aufgabe.owner_sub == me.sub, Aufgabe.herkunft == zeile["herkunft"])
    ).first() is not None:
        zeile["herkunft"] = None
    if zeile.get("anlege_schluessel") and _mit_schluessel(db, me, zeile["anlege_schluessel"]):
        zeile["anlege_schluessel"] = None
    aufgabe = korb.dict_als_zeile(Aufgabe, zeile)
    db.add(aufgabe)
    # Wer auf sie wartete und seither auf nichts wartet, wartet wieder.
    wartende = [i for i in daten.get("wartende") or [] if isinstance(i, str)]
    if wartende:
        db.execute(
            update(Aufgabe)
            .where(Aufgabe.owner_sub == me.sub, Aufgabe.id.in_(wartende), Aufgabe.wartet_auf_id.is_(None))
            .values(wartet_auf_id=aufgabe.id)
        )
    db.delete(eintrag)
    db.commit()
    db.refresh(aufgabe)
    belegung.melden(hintergrund, db, me, zeit=aufgabe.start is not None,
                    frist=aufgabe.faellig is not None)
    return _mit_wartet(db, me, [aufgabe])[0]


@router.delete("/papierkorb/{eintrag_id}", status_code=status.HTTP_204_NO_CONTENT)
def papierkorb_endgueltig(
    eintrag_id: int,
    hintergrund: BackgroundTasks,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> Response:
    eintrag = _korb_eintrag(db, me, eintrag_id)
    alte_id = eintrag.alte_id
    db.delete(eintrag)
    db.commit()
    notizen.vormerken(hintergrund, me, alte_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def papierkorb_bereinigen() -> int:
    """Taeglicher Lauf ueber alle Konten (Lebenszyklus in main.py).

    Vor dem Entfernen raeumt er die Verknuepfungen in den Notizen ab, wie das
    endgueltige Loeschen von Hand; sonst bliebe dort eine Verknuepfung auf eine
    Aufgabe, die es nicht mehr gibt.
    """
    from .db import SessionLocal

    with SessionLocal() as db:
        abgelaufen = [(e.owner_sub, e.alte_id) for e in korb.abgelaufene(db, Papierkorb)]
        anzahl = korb.bereinigen(db, Papierkorb)
        db.commit()
    for sub, alte_id in abgelaufen:
        notizen._abraeumen(Me(sub=sub, email=""), alte_id)
    return anzahl


def _hole_liste(db: Session, me: Me, liste_id: str) -> Liste:
    liste_ = db.execute(
        select(Liste).where(Liste.id == liste_id, Liste.owner_sub == me.sub)
    ).scalar_one_or_none()
    if liste_ is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Liste nicht gefunden")
    return liste_


def _listen_aus(db: Session, me: Me, listen: list[Liste]) -> list[ListeAus]:
    offen = dict(db.execute(
        select(Aufgabe.liste_id, func.count())
        .where(Aufgabe.owner_sub == me.sub, Aufgabe.erledigt.is_(False), Aufgabe.liste_id.is_not(None))
        .group_by(Aufgabe.liste_id)
    ).all())
    return [
        ListeAus(id=l.id, name=l.name, position=l.position, vertraulich=bool(l.vertraulich),
                 offen=offen.get(l.id, 0))
        for l in listen
    ]


@router.get("/listen", response_model=list[ListeAus])
def listen(me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> list[ListeAus]:
    _startlisten(db, me)
    alle = list(db.execute(
        select(Liste).where(Liste.owner_sub == me.sub).order_by(Liste.position, Liste.erstellt_am)
    ).scalars())
    return _listen_aus(db, me, alle)


@router.post("/listen", response_model=ListeAus, status_code=status.HTTP_201_CREATED)
def liste_anlegen(daten: ListeNeu, me: Me = Depends(verify_jwt), db: Session = Depends(get_db)) -> ListeAus:
    _startlisten(db, me)
    hoechste = db.execute(
        select(func.max(Liste.position)).where(Liste.owner_sub == me.sub)
    ).scalar()
    neu = Liste(owner_sub=me.sub, name=daten.name, position=(hoechste or 0) + 1,
                vertraulich=daten.vertraulich)
    db.add(neu)
    db.commit()
    db.refresh(neu)
    return _listen_aus(db, me, [neu])[0]


@router.put("/listen/{liste_id}", response_model=ListeAus)
def liste_aendern(
    liste_id: str, daten: ListeAenderung, hintergrund: BackgroundTasks,
    me: Me = Depends(verify_jwt), db: Session = Depends(get_db),
) -> ListeAus:
    liste_ = _hole_liste(db, me, liste_id)
    war_vertraulich = bool(liste_.vertraulich)
    if daten.name is not None:
        if not daten.name.strip():
            raise _unzulaessig("Name ist leer")
        liste_.name = daten.name.strip()
    if daten.position is not None:
        liste_.position = daten.position
    if daten.vertraulich is not None:
        liste_.vertraulich = daten.vertraulich
    db.commit()
    db.refresh(liste_)
    # Vertraulichkeit steuert den Titel im Kalender ("privater Termin"): ein
    # Wechsel muss beide Spiegel neu melden, sonst bleibt der alte Titel stehen.
    if bool(liste_.vertraulich) != war_vertraulich:
        belegung.melden(hintergrund, db, me, zeit=True, frist=True)
    return _listen_aus(db, me, [liste_])[0]


@router.delete("/listen/{liste_id}", status_code=status.HTTP_204_NO_CONTENT)
def liste_aufloesen(
    liste_id: str, hintergrund: BackgroundTasks,
    me: Me = Depends(verify_jwt), db: Session = Depends(get_db),
) -> Response:
    """Die Liste geht, ihre Aufgaben bleiben und stehen unter „Nicht zugeordnet"."""
    liste_ = _hole_liste(db, me, liste_id)
    war_vertraulich = bool(liste_.vertraulich)
    db.delete(liste_)
    db.execute(
        update(Aufgabe)
        .where(Aufgabe.owner_sub == me.sub, Aufgabe.liste_id == liste_id)
        .values(liste_id=None)
    )
    db.commit()
    # Aus einer vertraulichen Liste geloest, tragen die Aufgaben wieder ihren Titel.
    if war_vertraulich:
        belegung.melden(hintergrund, db, me, zeit=True, frist=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Tag planen -----------------------------------------------------------


def _parse(wert: str) -> datetime:
    return berlin_naiv(datetime.fromisoformat(wert.replace("Z", "+00:00")))


def _minuten(uhrzeit: str) -> int:
    stunde, minute = uhrzeit.split(":")
    return int(stunde) * 60 + int(minute)


def _uhrzeit(minuten: int) -> str:
    return f"{minuten // 60:02d}:{minuten % 60:02d}"


def _fenster_am_tag(aufgabe: Aufgabe, tag: date) -> list[dict] | None:
    """Wann die Aufgabe an diesem Tag liegen darf; ``None`` heisst jederzeit.

    Zeitfenster des Wochentags, geschnitten mit der Tageszeit, wenn beides
    gesetzt ist. Eine leere Liste heisst: an diesem Tag gar nicht. Geht als
    ``fenster`` an den Planer des Kalenders, damit er im Fenster sucht, statt
    dass ``_passt_nicht`` seinen Vorschlag hinterher verwirft.
    """
    raeume: list[tuple[int, int]] | None = None
    if aufgabe.zeitfenster:
        raeume = [
            (_minuten(f["von"]), _minuten(f["bis"]))
            for f in aufgabe.zeitfenster
            if tag.weekday() in f["tage"]
        ]
    if aufgabe.tageszeit:
        tz_von, tz_bis = TAGESZEITEN[aufgabe.tageszeit]
        if raeume is None:
            raeume = [(tz_von, tz_bis)]
        else:
            raeume = [
                (max(v, tz_von), min(b, tz_bis)) for v, b in raeume if max(v, tz_von) < min(b, tz_bis)
            ]
    if raeume is None:
        return None
    return [{"von": _uhrzeit(v), "bis": _uhrzeit(b)} for v, b in raeume]


def _passt_nicht(aufgabe: Aufgabe, start: datetime, ende: datetime) -> str | None:
    """``zeitfenster`` oder ``tageszeit``, wenn der Vorschlag ausserhalb liegt."""
    von = start.hour * 60 + start.minute
    bis = von + int((ende - start).total_seconds() // 60)
    if aufgabe.zeitfenster:
        tag = start.weekday()
        if not any(
            tag in f["tage"] and _minuten(f["von"]) <= von and bis <= _minuten(f["bis"])
            for f in aufgabe.zeitfenster
        ):
            return "zeitfenster"
    if aufgabe.tageszeit:
        grenze_von, grenze_bis = TAGESZEITEN[aufgabe.tageszeit]
        if not (grenze_von <= von < grenze_bis):
            return "tageszeit"
    return None


@router.post("/planen", response_model=Plan)
def planen(
    daten: PlanAnfrage,
    hintergrund: BackgroundTasks,
    me: Me = Depends(verify_jwt),
    db: Session = Depends(get_db),
) -> Plan:
    """Erst rechnen, dann fragen: ``festlegen=false`` aendert nichts.

    Kandidaten sind offene Aufgaben ohne Zeit, die entweder im Vorrat liegen
    oder an genau diesen Tag geheftet sind; Projektaufgaben nur geheftet oder
    faellig. Was an diesem Tag schon eine Zeit
    hat, geht als belegt mit, denn der Kalender kennt es nicht als Termin.
    """
    offen = list(db.execute(
        select(Aufgabe).where(Aufgabe.owner_sub == me.sub, Aufgabe.erledigt.is_(False))
    ).scalars())
    wartend = _wartende(db, me, offen, daten.datum)
    # Projektfristen nur holen, wenn es Projektaufgaben ohne eigene Frist gibt.
    pfristen = projekte.fristen(me) if any(a.projekt and a.faellig is None for a in offen) else {}
    geerbt: dict[str, date] = {}
    kandidaten = []
    fenster: dict[str, list[dict] | None] = {}
    nicht_an_dem_tag: list[PlanZurueck] = []
    for a in offen:
        if a.termin_id is not None:
            continue
        # Eine Zeit vor dem Plantag ist verpasst und sperrt nicht mehr: sonst
        # nahm „Tag planen“ eine gestern liegengebliebene Aufgabe nie wieder auf,
        # und sie stand ohne Uhrzeit und ohne Weg zurueck auf heute.
        if a.start is not None and a.start.date() >= daten.datum:
            continue
        if a.tag is not None and a.tag > daten.datum:
            continue
        if a.id in wartend:
            continue
        if a.wo in ("unterwegs", "ort"):
            continue
        if a.projekt and a.tag is None:
            if a.faellig is not None:
                if a.faellig > daten.datum:
                    continue
            else:
                pf = projekte.geerbte_frist(a.projekt, a.weitere_projekte, pfristen)
                if pf is None or pf - timedelta(days=projekte.VORLAUF_TAGE) > daten.datum:
                    continue
                geerbt[a.id] = pf
        # „Das nehm ich heute“: nur die gewaehlten, die bekommen dann die besten Fenster.
        if daten.nur and a.id not in daten.nur:
            continue
        fenster[a.id] = _fenster_am_tag(a, daten.datum)
        if fenster[a.id] == []:
            grund = "zeitfenster" if a.zeitfenster else "tageszeit"
            nicht_an_dem_tag.append(PlanZurueck(aufgabe_id=a.id, titel=a.titel, grund=grund))
            continue
        kandidaten.append(a)
    # Ende wie in der Meldung an den Kalender (``belegung.ende_von``): eine
    # Aufgabe mit Start und Dauer, aber ohne Ende, fehlte hier und wurde ueberplant.
    belegt = [
        {"start": a.start.isoformat(), "end": ende.isoformat()}
        for a in offen
        if a.start and a.start.date() == daten.datum
        and (ende := belegung.ende_von(a)) is not None and ende > a.start
    ]
    anfrage = {
        "date": daten.datum.isoformat(),
        "aufgaben": [
            {
                "id": a.id,
                "title": a.titel,
                "priority": a.prioritaet,
                **({"estimated_minutes": a.dauer_min} if a.dauer_min else {}),
                "energy_required": _ENERGIE_ENGLISCH[energie.wirksam(a)],
                **({"due_date": f.isoformat()} if (f := a.faellig or geerbt.get(a.id)) else {}),
                **({"fenster": fenster[a.id]} if fenster[a.id] else {}),
            }
            for a in kandidaten
        ],
        "belegt": belegt,
    }
    try:
        antwort = kalender.aufruf(me, "POST", "/api/assistant/vorschlag", json=anfrage) or {}
    except kalender.KalenderNichtErreichbar as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Kalender nicht erreichbar") from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Kalender lehnte ab: {exc.response.status_code}") from exc

    nach_id = {a.id: a for a in kandidaten}
    vorschlaege = []
    zurueck = list(nicht_an_dem_tag)
    for v in antwort.get("suggestions", []):
        aufgabe = nach_id.get(v.get("todo_id"))
        if aufgabe is None:
            continue
        vorschlag = PlanVorschlag(
            aufgabe_id=aufgabe.id,
            titel=v.get("title", ""),
            start=_parse(v["start"]),
            ende=_parse(v["end"]),
            minuten=int(v.get("minutes") or 0),
            grund=v.get("reason"),
        )
        abweichung = _passt_nicht(aufgabe, vorschlag.start, vorschlag.ende)
        if abweichung:
            zurueck.append(PlanZurueck(aufgabe_id=aufgabe.id, titel=aufgabe.titel, grund=abweichung))
        else:
            vorschlaege.append(vorschlag)
    zurueck += [
        PlanZurueck(aufgabe_id=d["todo_id"], titel=d.get("title", ""), grund=d.get("reason") or "")
        for d in antwort.get("deferred", [])
        if d.get("todo_id") in nach_id
    ]
    genannt = {v.aufgabe_id for v in vorschlaege} | {z.aufgabe_id for z in zurueck}
    ohne_fenster = [a.titel for a in kandidaten if a.id not in genannt]

    if daten.festlegen:
        for v in vorschlaege:
            aufgabe = nach_id[v.aufgabe_id]
            aufgabe.tag = daten.datum
            aufgabe.start = v.start
            aufgabe.ende = v.ende
        db.commit()
        if vorschlaege:
            belegung.vormerken(hintergrund, db, me)

    return Plan(
        datum=daten.datum,
        festgelegt=daten.festlegen,
        minuten=sum(v.minuten for v in vorschlaege),
        vorschlaege=vorschlaege,
        zurueck=zurueck,
        ohne_fenster=ohne_fenster,
    )


# --- Was der Kalender zum Tag beitraegt -----------------------------------


@router.get("/tag", response_model=TagAus)
def tag(datum: date = Query(...), me: Me = Depends(verify_jwt)) -> TagAus:
    """Kapazitaet, freie Zeit und Tagesziele aus dem Kalender.

    Fail-soft: ohne Kalender bleibt die Aufgabenliste voll benutzbar, hier
    steht dann nur ``kalender_erreichbar: false``. Die Aufgaben selbst haengen
    nicht an diesem Aufruf.
    """
    try:
        ziele_roh = kalender.aufruf(me, "GET", "/api/goals", params={"date": datum.isoformat()}) or []
        heute = datetime.now(BERLIN).date()
        bild = kalender.aufruf(me, "GET", "/api/assistant/today") if datum == heute else None
    except (kalender.KalenderNichtErreichbar, httpx.HTTPStatusError):
        return TagAus(datum=datum, kalender_erreichbar=False)
    kap = (bild or {}).get("capacity") or None
    return TagAus(
        datum=datum,
        kalender_erreichbar=True,
        kapazitaet=Kapazitaet(
            stufe=kap.get("level"), grund=kap.get("reason"), deckel_min=kap.get("cap_minutes")
        ) if kap else None,
        frei_min=(bild or {}).get("free_minutes"),
        ziele=[
            Ziel(id=z["id"], titel=z.get("title", ""), prioritaet=z.get("priority", "B"),
                 status=z.get("status", "planned"))
            for z in ziele_roh
            if isinstance(z, dict) and z.get("id")
        ],
    )


# --- Tagesziele: sie bleiben im Kalender, hier nur der Durchgang ----------


def _kalender_schreiben(me: Me, methode: str, pfad: str, **kw) -> dict | None:
    try:
        return kalender.aufruf(me, methode, pfad, **kw)
    except kalender.KalenderNichtErreichbar as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Kalender nicht erreichbar") from exc
    except httpx.HTTPStatusError as exc:
        # 404 bleibt 404: die Warteschlange der App wertet ein schon geloeschtes Ziel als erledigt.
        code = exc.response.status_code
        raise HTTPException(code if 400 <= code < 500 else 502, "Kalender lehnte ab") from exc


def _ziel(z: dict | None) -> Ziel:
    z = z or {}
    return Ziel(id=z.get("id", ""), titel=z.get("title", ""), prioritaet=z.get("priority", "B"),
                status=z.get("status", "planned"))


@router.post("/ziele", response_model=Ziel, status_code=status.HTTP_201_CREATED)
def ziel_anlegen(
    daten: ZielNeu,
    me: Me = Depends(verify_jwt),
    kennung: str | None = Header(None, alias="Idempotency-Key", min_length=8, max_length=64),
) -> Ziel:
    felder = {
        "title": daten.titel, "date": daten.datum.isoformat(), "priority": daten.prioritaet,
    }
    if kennung is not None:
        felder["anlege_schluessel"] = kennung
    return _ziel(_kalender_schreiben(me, "POST", "/api/goals", json=felder))


@router.put("/ziele/{ziel_id}", response_model=Ziel)
def ziel_aendern(ziel_id: str, daten: ZielAenderung, me: Me = Depends(verify_jwt)) -> Ziel:
    namen = {"titel": "title", "prioritaet": "priority", "status": "status"}
    koerper = {namen[f]: getattr(daten, f) for f in daten.model_fields_set if getattr(daten, f) is not None}
    return _ziel(_kalender_schreiben(me, "PUT", f"/api/goals/{ziel_id}", json=koerper))


@router.delete("/ziele/{ziel_id}", status_code=status.HTTP_204_NO_CONTENT)
def ziel_loeschen(ziel_id: str, me: Me = Depends(verify_jwt)) -> Response:
    _kalender_schreiben(me, "DELETE", f"/api/goals/{ziel_id}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
