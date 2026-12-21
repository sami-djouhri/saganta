"""Geplante Zeit an den Kalender melden (Entscheid 2026-11-13).

Der Gewohnheits-Planer des Kalenders muss wissen, wann eine Aufgabe eingeplant
ist, sonst legt er Lernen oder Sport darauf. Dieser Dienst meldet deshalb nach
jeder Aenderung, die eine geplante Zeit beruehrt, die **ganze** Liste der
kuenftigen Aufgaben mit Uhrzeit an den kalender-bff
(`PUT /api/planung/belegungen/aufgaben`).

Ganze Liste statt Einzelmeldung: eine verlorene Meldung heilt die naechste.
Aufgaben aus einer vertraulichen Liste (`Liste.vertraulich`, K20) gehen als
„privater Termin“ hinaus: der Kalender braucht nur die Zeit, und was er
speichert, kann er auch zeigen.
Seit 2026-12-13 geht eine zweite Liste denselben Weg: alle offenen Aufgaben
mit Frist (`PUT /api/planung/faelligkeiten/aufgaben`). Vorschlaege und Uebersicht
des Kalenders lasen vorher seine leere Todo-Tabelle und zeigten nie eine faellige
Aufgabe. Gemeldet wird die Frist, nicht „ueberfaellig“: das rechnet der Kalender
aus dem Tag, weil es sich um Mitternacht ohne jede Bearbeitung aendert.
Im Hintergrund und fail-soft: das Speichern einer Aufgabe haengt nicht am
Kalender, und der plant betroffene Wochen neu (Sekunden bei 0,25 CPU).
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta

import structlog
from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import energie, kalender
from .auth import Me
from .models import Aufgabe, Liste, ListenAngelegt, Papierkorb
from .schemas import BERLIN

log = structlog.get_logger()
PFAD = "/api/planung/belegungen/aufgaben"
PFAD_FRISTEN = "/api/planung/faelligkeiten/aufgaben"
HOECHSTENS = 500  # wie der Kalender annimmt
NEUTRAL = "privater Termin"

# Reihenfolge der Meldungen (Befund abb1d114): jede Meldung ist ein Vollstand,
# geschickt aus dem Threadpool. Zwei kurz nacheinander konnten sich ueberholen,
# dann ersetzte die aeltere im Kalender die neuere bis zur naechsten Aenderung.
# Jetzt traegt jeder Schnappschuss einen Stand (monotone Uhr), gesendet wird je
# Art und Konto nacheinander, und ein Stand, der aelter ist als der zuletzt
# gesendete, faellt weg. Reicht bei einem Prozess (uvicorn ohne --workers).
_sperren: dict[tuple[str, str], threading.Lock] = {}
_gesendet: dict[tuple[str, str], int] = {}
_sperren_sperre = threading.Lock()


def stand() -> int:
    return time.monotonic_ns()


def _der_reihe_nach(art: str, me: Me, stand_ns: int, senden) -> bool:
    """``senden()`` nur, wenn kein neuerer Stand derselben Art schon draussen ist.
    Der Stand gilt mit dem Versuch als gesendet, auch wenn er scheitert: der aeltere
    Inhalt waere ohnehin falsch, und die naechste Aenderung heilt."""
    schluessel = (art, me.sub)
    with _sperren_sperre:
        sperre = _sperren.setdefault(schluessel, threading.Lock())
    with sperre:
        if stand_ns <= _gesendet.get(schluessel, -1):
            log.info("belegung.ueberholt", art=art)
            return False
        _gesendet[schluessel] = stand_ns
        senden()
        return True


def ende_von(a: Aufgabe) -> datetime | None:
    """Ende einer geplanten Aufgabe; ohne ``ende`` aus der Dauer. Eine Regel fuer alle Leser."""
    if a.ende is not None:
        return a.ende
    if a.dauer_min:
        return a.start + timedelta(minutes=a.dauer_min)
    return None


def liste(db: Session, me: Me) -> list[dict]:
    """Offene Aufgaben mit Uhrzeit, die noch nicht vorbei sind (Berliner Wanduhr)."""
    jetzt = datetime.now(BERLIN).replace(tzinfo=None)
    zeilen = db.execute(
        select(Aufgabe).where(
            Aufgabe.owner_sub == me.sub,
            Aufgabe.erledigt.is_(False),
            Aufgabe.start.is_not(None),
        )
    ).scalars()
    vertraulich = set(db.execute(
        select(Liste.id).where(Liste.owner_sub == me.sub, Liste.vertraulich.is_(True))
    ).scalars())
    eintraege = []
    for a in zeilen:
        ende = ende_von(a)
        if ende is None or ende <= a.start or ende <= jetzt:
            continue
        eintraege.append({
            "id": a.id,
            "titel": NEUTRAL if a.liste_id in vertraulich else (a.titel or "")[:300],
            "start": a.start.isoformat(),
            "ende": ende.isoformat(),
        })
    return eintraege


def _senden(me: Me, eintraege: list[dict], stand_ns: int | None = None) -> None:
    def los() -> None:
        try:
            antwort = kalender.aufruf(me, "PUT", PFAD, json={"eintraege": eintraege})
            log.info("belegung.gemeldet", anzahl=len(eintraege),
                     neu_geplant=(antwort or {}).get("wochen_neu_geplant"))
        except Exception as exc:  # noqa: BLE001 - fail-soft, die naechste Meldung heilt
            log.warning("belegung.nicht_gemeldet", fehler=repr(exc)[:200], anzahl=len(eintraege))
    _der_reihe_nach("belegung", me, stand() if stand_ns is None else stand_ns, los)


def vormerken(hintergrund: BackgroundTasks, db: Session, me: Me) -> None:
    """Liste jetzt lesen (die Sitzung endet mit der Anfrage), senden danach."""
    eintraege = liste(db, me)
    hintergrund.add_task(_senden, me, eintraege, stand())  # Stand NACH dem Lesen


def fristen(db: Session, me: Me) -> list[dict]:
    """Offene Aufgaben mit Frist, frueheste zuerst, hoechstens ``HOECHSTENS``.

    Auch geplante: die Frist ist ein Versprechen nach aussen und gilt
    unabhaengig davon, ob eine Zeit eingeplant ist.
    """
    zeilen = db.execute(
        select(Aufgabe).where(
            Aufgabe.owner_sub == me.sub,
            Aufgabe.erledigt.is_(False),
            Aufgabe.faellig.is_not(None),
        ).order_by(Aufgabe.faellig, Aufgabe.id).limit(HOECHSTENS)
    ).scalars().all()
    vertraulich = set(db.execute(
        select(Liste.id).where(Liste.owner_sub == me.sub, Liste.vertraulich.is_(True))
    ).scalars())
    return [{
        "id": a.id,
        "titel": NEUTRAL if a.liste_id in vertraulich else (a.titel or "")[:300],
        "faellig": a.faellig.isoformat(),
        "ab": a.wartet_bis.isoformat() if a.wartet_bis else None,
        "prioritaet": a.prioritaet if a.prioritaet in ("niedrig", "mittel", "hoch") else "mittel",
        "energie": energie.wirksam(a),
        "dauer_min": a.dauer_min if a.dauer_min and 1 <= a.dauer_min <= 1440 else None,
    } for a in zeilen]


def _fristen_senden(me: Me, eintraege: list[dict], stand_ns: int | None = None) -> None:
    def los() -> None:
        try:
            antwort = kalender.aufruf(me, "PUT", PFAD_FRISTEN, json={"eintraege": eintraege})
            log.info("fristen.gemeldet", anzahl=len(eintraege), **{
                k: (antwort or {}).get(k) for k in ("neu", "geaendert", "entfernt")})
        except Exception as exc:  # noqa: BLE001 - fail-soft, die naechste Meldung heilt
            log.warning("fristen.nicht_gemeldet", fehler=repr(exc)[:200], anzahl=len(eintraege))
    _der_reihe_nach("fristen", me, stand() if stand_ns is None else stand_ns, los)


def melden(hintergrund: BackgroundTasks, db: Session, me: Me, *, zeit: bool, frist: bool) -> None:
    """Belegungen (``zeit``) und/oder Fristen (``frist``) nach einer Aenderung melden."""
    if zeit:
        vormerken(hintergrund, db, me)
    if frist:
        eintraege = fristen(db, me)
        hintergrund.add_task(_fristen_senden, me, eintraege, stand())


def fristen_alle_melden() -> int:
    """Fristen jedes Kontos melden, auch leer; beim Start und dann taeglich.

    Fuellt den Kalender beim ersten Ausrollen (sonst kennte er eine Frist erst
    nach ihrer naechsten Bearbeitung) und heilt verlorene Meldungen.

    Gibt 0 zurueck: die Schleife ``korb.taeglich`` schreibt sonst
    „papierkorb.bereinigt“ ins Log, und das waere hier falsch. Die Zahl steht
    in der eigenen Zeile ``fristen.alle_gemeldet``.

    Alle Konten, die der Dienst kennt (Aufgaben jeder Art, Papierkorb,
    angelegte Startlisten), nicht nur die mit offener Frist:
    scheitert die leere Meldung nach der letzten erledigten Frist, haette ein
    Konto ohne offene Frist sonst nie wieder gemeldet, und die alte Frist bliebe
    dauerhaft im Kalender stehen.
    """
    from .db import SessionLocal

    with SessionLocal() as db:
        konten = sorted(
            set(db.execute(select(Aufgabe.owner_sub).distinct()).scalars())
            | set(db.execute(select(Papierkorb.owner_sub).distinct()).scalars())
            | set(db.execute(select(ListenAngelegt.owner_sub)).scalars())
        )
        listen = []
        for sub in konten:
            eintraege = fristen(db, Me(sub=sub, email=""))
            listen.append((sub, stand(), eintraege))
    for sub, s, eintraege in listen:
        _fristen_senden(Me(sub=sub, email=""), eintraege, s)
    log.info("fristen.alle_gemeldet", konten=len(listen))
    return 0
