"""Der Morgenplan: jeden Morgen bekommt das Dringende eine Zeit, der Rest ist Vorschlag.

Seit 2026-12-12 (Entscheid, K17 „Vorschlag mit Bestaetigung“) legt er
nur noch **dringende** Aufgaben fest: Prioritaet hoch und heute faellig oder
ueberfaellig (`dringend`). Alles andere bleibt ohne Zeit und steht in Web und
App unter „Tag planen“ als Vorschlag, aus dem man waehlt, was man heute nimmt
(`PlanAnfrage.nur`). Gewohnheiten plant der Kalender weiter selbst. Vom 23.11.
bis zum 12.12. legte er alle Kandidaten fest.

Bis zum Umzug der Aufgaben (2026-11-03) tat das der Sekretaer des Kalenders
(``auto_plan_todos`` im Morgen-Tick). Der liest seither eine leere Tabelle und
plant nichts mehr, und zwar ohne Fehlermeldung. Der Morgenplan sitzt deshalb
hier, wo die Aufgaben liegen, und nimmt genau den Weg des Knopfs „Tag planen“
(``routes.planen`` mit ``festlegen``): Kandidaten, Fenster, Belegtes und die
Meldung der Zeiten an den Kalender sind damit dieselben.

Verbindlich, aber umkehrbar: eine geplante Aufgabe hat danach Tag und Zeit,
und wer sie verschiebt oder die Zeit loescht, bekommt sie nicht wieder hinein
(``planen`` nimmt nur Aufgaben ohne Zeit fuer heute).

Einmal je Tag und Konto, gemerkt im Speicher. Nach einem Neustart im Fenster
laeuft er noch einmal; das ist harmlos, weil schon Geplantes eine Zeit hat und
kein Kandidat mehr ist.

Faellt der Kalender aus, bleibt der Tag ungeplant und der Lauf versucht es im
naechsten Takt wieder, solange das Fenster offen ist.
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import structlog
from fastapi import BackgroundTasks, HTTPException
from saganta_dienst.auth import Me
from sqlalchemy import select

from .config import settings
from .db import SessionLocal
from .models import Aufgabe
from .schemas import PlanAnfrage

log = structlog.get_logger()
BERLIN = ZoneInfo("Europe/Berlin")
TAKT_S = 300
#: Nach dieser Uhrzeit plant der Morgenplan nicht mehr: ein halber Tag ist vorbei,
#: und wer bis dahin nichts geplant hat, will das selbst entscheiden.
FENSTER_ENDE = time(12, 0)

_erledigt: dict[str, date] = {}


def im_fenster(jetzt: datetime) -> bool:
    von = settings.morgenplan_uhrzeit
    return von <= jetzt.time() < FENSTER_ENDE


def konten_mit_offenen(db) -> list[str]:
    return sorted(db.execute(
        select(Aufgabe.owner_sub).where(Aufgabe.erledigt.is_(False)).distinct()
    ).scalars())


def dringend(a: Aufgabe, heute: date) -> bool:
    """Hoch und heute faellig oder ueberfaellig: das kommt ohne Rueckfrage in den Tag."""
    return a.prioritaet == "hoch" and a.faellig is not None and a.faellig <= heute


def _dringende(db, sub: str, heute: date) -> list[str]:
    offen = db.execute(select(Aufgabe).where(
        Aufgabe.owner_sub == sub, Aufgabe.erledigt.is_(False), Aufgabe.start.is_(None),
    )).scalars()
    return [a.id for a in offen if dringend(a, heute)]


def _hintergrund_ausfuehren(hintergrund: BackgroundTasks) -> None:
    for aufgabe in hintergrund.tasks:
        aufgabe.func(*aufgabe.args, **aufgabe.kwargs)


def lauf(jetzt: datetime | None = None, planen: Callable | None = None) -> dict[str, int]:
    """Legt heute fuer jedes Konto, das noch nicht dran war, das Dringende fest.

    Gibt je Konto die Zahl festgelegter Aufgaben zurueck. Ein Konto, bei dem der
    Kalender nicht antwortet, fehlt im Ergebnis und kommt im naechsten Takt wieder.
    """
    if planen is None:
        from .routes import planen
    jetzt = jetzt or datetime.now(BERLIN)
    if not settings.morgenplan or not im_fenster(jetzt):
        return {}
    heute = jetzt.date()
    ergebnis: dict[str, int] = {}
    with SessionLocal() as db:
        for sub in konten_mit_offenen(db):
            if _erledigt.get(sub) == heute:
                continue
            ids = _dringende(db, sub, heute)
            if not ids:
                # Nichts Dringendes: kein Aufruf am Kalender, der Rest ist Vorschlag.
                _erledigt[sub] = heute
                ergebnis[sub] = 0
                continue
            hintergrund = BackgroundTasks()
            try:
                plan = planen(PlanAnfrage(datum=heute, festlegen=True, nur=ids), hintergrund, Me(sub=sub), db)
            except HTTPException as fehler:
                log.warning("morgenplan.kalender", status=fehler.status_code)
                db.rollback()
                continue
            _hintergrund_ausfuehren(hintergrund)
            _erledigt[sub] = heute
            ergebnis[sub] = len(plan.vorschlaege)
    if ergebnis:
        log.info("morgenplan.gelaufen", konten=len(ergebnis), aufgaben=sum(ergebnis.values()))
    return ergebnis


async def schleife() -> None:
    """Fuer den Lebenszyklus: alle fuenf Minuten nachsehen, ob der Morgen dran ist."""
    while True:
        try:
            await asyncio.to_thread(lauf)
        except Exception:  # noqa: BLE001
            log.exception("morgenplan.gescheitert")
        await asyncio.sleep(TAKT_S)


def vergessen() -> None:
    """Nur fuer Tests."""
    _erledigt.clear()
