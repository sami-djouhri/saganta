"""`/api/leser/*`: Leseansicht der Saganta-News-App je Konto (seit 2026-11-28).

Derselbe Vertrag wie vorher in der Engine (`docker/nachrichten/app/api/
routes_leser.py`), damit die App nur die Adresse wechselt. Die Artikel kommen
aus dem Pool, den `ingest.poll_engine` aus der Engine fuellt; Kennungen nach
aussen sind die der Engine (`FeedItem.engine_id`, Story-ID der Engine), damit
der uebernommene Bestand und die Konsumenten dieselben Nummern sehen.

Nicht hier: `/ich` und `/admin/feeds`. Die Quellen gehoeren der Engine (sie
nimmt die Nachrichten) und werden dort verwaltet.

Mandantentrennung liegt in jeder Abfrage am `sub` aus dem Token, nie an einem
Parameter.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import httpx
import structlog
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from . import leser_themen as lt
from .auth import CurrentUser, Me
from .config import settings
from .db import get_db
from .models import EngineStory, FeedItem, FeedSource, LeserProfil, UserItemState

router = APIRouter()
_log = structlog.get_logger()

FENSTER_STUNDEN = 48
_TAGESTYPEN = ("Arbeit", "Schule", "Urlaub", "Feiertag", "Wochenende")


# ── Profil ────────────────────────────────────────────────────────────

class ThemaSchalter(BaseModel):
    app: bool | None = None
    briefing: bool | None = None


class ProfilPatch(BaseModel):
    themen: dict[str, ThemaSchalter] | None = None
    im_haushalt: bool | None = None
    briefing_minuten: int | None = Field(None, ge=1, le=15)
    # {"Arbeit": "06:30", ...}; "" oder null = an dem Tagestyp keine feste Zeit
    briefing_zeiten: dict[str, str | None] | None = None
    gewichte_zuruecksetzen: bool = False


def _anlegen_falls_fehlt(db: Session, modell, **werte) -> None:
    """Legt eine Zeile an, wenn es sie noch nicht gibt, ohne Wettlauf.

    Vorher: lesen, fehlt, ``db.add``. Zwei gleichzeitige erste Aktionen
    (Lesen und Merken desselben Artikels) legten beide an, der zweite Commit
    scheiterte am Primaerschluessel und die Aktion war verloren (Befund
    2026-12-12). ``INSERT ... ON CONFLICT DO NOTHING`` haelt zudem ab hier die
    Schreibsperre, das folgende Lesen sieht also auch eine parallel angelegte Zeile.
    """
    if db.get_bind().dialect.name == "sqlite":
        db.execute(sqlite_insert(modell).values(**werte).on_conflict_do_nothing())
    else:
        db.add(modell(**werte))
        db.flush()


def profil_von(db: Session, sub: str) -> LeserProfil:
    p = db.get(LeserProfil, sub)
    if p is None:
        _anlegen_falls_fehlt(db, LeserProfil, sub=sub, im_haushalt=True, briefing_minuten=3)
        db.commit()
        p = db.get(LeserProfil, sub)
    return p


def _profil_out(p: LeserProfil) -> dict:
    return {
        "themen": lt.themen_schalter(p.themen_json),
        "themen_namen": {k: v[0] for k, v in lt.THEMEN.items()},
        "gewichte": lt.gewichte_von(p.gewichte_json),
        "im_haushalt": bool(p.im_haushalt),
        "briefing_minuten": p.briefing_minuten or 3,
        "briefing_zeiten": lt._json(p.briefing_zeiten_json, {}),
    }


@router.get("/profil")
def profil_lesen(me: Me = CurrentUser, db: Session = Depends(get_db)):
    return _profil_out(profil_von(db, me.sub))


@router.patch("/profil")
def profil_aendern(body: ProfilPatch, me: Me = CurrentUser, db: Session = Depends(get_db)):
    p = profil_von(db, me.sub)
    if body.themen is not None:
        unbekannt = set(body.themen) - set(lt.THEMEN)
        if unbekannt:
            raise HTTPException(422, f"unbekannte Themen: {sorted(unbekannt)}")
        gesetzt = lt._json(p.themen_json, {})
        for name, schalter in body.themen.items():
            eintrag = gesetzt.get(name, {})
            eintrag.update(schalter.model_dump(exclude_none=True))
            gesetzt[name] = eintrag
        p.themen_json = json.dumps(gesetzt, ensure_ascii=False, sort_keys=True)
    if body.im_haushalt is not None:
        p.im_haushalt = body.im_haushalt
    if body.briefing_minuten is not None:
        p.briefing_minuten = body.briefing_minuten
    if body.briefing_zeiten is not None:
        zeiten = lt._json(p.briefing_zeiten_json, {})
        for typ, zeit in body.briefing_zeiten.items():
            if typ not in _TAGESTYPEN:
                raise HTTPException(422, f"unbekannter Tagestyp: {typ}")
            if zeit:
                try:
                    datetime.strptime(zeit, "%H:%M")
                except ValueError as exc:
                    raise HTTPException(422, f"Uhrzeit HH:MM erwartet: {zeit}") from exc
                zeiten[typ] = zeit
            else:
                zeiten.pop(typ, None)
        p.briefing_zeiten_json = json.dumps(zeiten, sort_keys=True)
    if body.gewichte_zuruecksetzen:
        p.gewichte_json = None
    db.commit()
    return _profil_out(p)


# ── Artikel und Stories ───────────────────────────────────────────────

def _kandidaten(db: Session, sub: str, stunden: int | None, nur_gemerkt: bool = False):
    """Engine-Artikel im Fenster mit Thema, eigenem Zustand und Rang.

    Gemerktes kennt kein Zeitfenster: die App fragt die Merkliste mit
    hoechstens sieben Tagen ab, und vor dem 2026-12-12 schnitt das Fenster
    aeltere gemerkte Artikel ab, bevor der Merk-Filter griff. Wer etwas merkt,
    will es auch nach einer Woche wiederfinden."""
    p = profil_von(db, sub)
    schalter = lt.themen_schalter(p.themen_json)
    gewichte = lt.gewichte_von(p.gewichte_json)
    abfrage = (
        db.query(FeedItem, FeedSource, UserItemState)
        .join(FeedSource, FeedSource.id == FeedItem.source_id)
        .outerjoin(UserItemState, (UserItemState.item_id == FeedItem.id) & (UserItemState.sub == sub))
        .filter(FeedItem.engine_id.isnot(None))
    )
    if nur_gemerkt:
        abfrage = abfrage.filter(UserItemState.bookmarked.is_(True))
    else:
        ab = datetime.now(timezone.utc) - timedelta(hours=stunden or FENSTER_STUNDEN)
        abfrage = abfrage.filter(FeedItem.fetched_at >= ab)
    zeilen = abfrage.all()
    out = []
    for item, quelle, zustand in zeilen:
        themen = lt.themen_von(item.themen)
        if not themen:
            continue
        b = lt.bewerte(item.grundwert, item.published_at or item.fetched_at, quelle.name,
                       themen, item.wohnort, gewichte)
        out.append((item, quelle, themen, b, zustand))
    return out, schalter


def _iso(t: datetime | None) -> str | None:
    if t is None:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).isoformat()


def _artikel_out(item: FeedItem, quelle: FeedSource, themen, b: lt.Bewertung,
                 z: UserItemState | None) -> dict:
    return {
        "id": item.engine_id, "titel": item.title, "quelle": quelle.name, "url": item.link,
        "kurztext": item.summary, "erschienen": _iso(item.published_at),
        "story_id": item.story_id, "themen": themen, "wohnort": item.wohnort,
        "rang": b.wert, "warum": b.warum,
        "gelesen": bool(z and z.read), "gemerkt": bool(z and z.bookmarked),
        "daumen": (z.daumen if z else 0) or 0,
    }


def _sichtbar(themen: list[str], schalter: dict, thema: str | None) -> bool:
    if thema:
        return thema in themen
    return any(schalter[t]["app"] for t in themen)


@router.get("/artikel")
def artikel(
    me: Me = CurrentUser, db: Session = Depends(get_db),
    thema: str | None = None, nur_ungelesen: bool = False, nur_gemerkt: bool = False,
    stunden: int | None = Query(None, ge=1, le=24 * 7),
    limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
):
    if thema and thema not in lt.THEMEN:
        raise HTTPException(422, f"unbekanntes Thema: {thema}")
    kandidaten, schalter = _kandidaten(db, me.sub, stunden, nur_gemerkt)
    zeilen = [k for k in kandidaten
              if _sichtbar(k[2], schalter, thema)
              and not (nur_ungelesen and k[4] and k[4].read)
              and not (nur_gemerkt and not (k[4] and k[4].bookmarked))]
    zeilen.sort(key=lambda k: k[3].wert, reverse=True)
    return {"artikel": [_artikel_out(*k) for k in zeilen[offset:offset + limit]],
            "gesamt": len(zeilen)}


@router.get("/artikel/{article_id}/volltext")
def artikel_volltext(article_id: int, me: Me = CurrentUser, db: Session = Depends(get_db)):
    """Volltext zur Leseansicht der App, aus der Engine (`/api/saganta/artikeltext`).

    Nur fuer Artikel, die Saganta News kennt; die Engine gibt ihn nur bei frei
    lesbaren Seiten heraus und nur 7 Tage lang. 404 heisst: Kurztext und Verweis.
    """
    if db.query(FeedItem.id).filter(FeedItem.engine_id == article_id).first() is None:
        raise HTTPException(404, "Artikel unbekannt")
    try:
        with httpx.Client(timeout=10.0) as c:
            r = c.get(f"{settings.nachrichten_url}/api/saganta/artikeltext",
                      params={"article_id": article_id})
    except httpx.HTTPError as exc:
        _log.warning("leser.volltext.engine", artikel=article_id, error=str(exc)[:160])
        raise HTTPException(502, "Engine nicht erreichbar")
    if r.status_code == 404:
        raise HTTPException(404, "Kein Volltext")
    if r.status_code != 200:
        raise HTTPException(502, f"Engine antwortete {r.status_code}")
    d = r.json()
    return {"id": article_id, "volltext": d.get("volltext") or "", "url": d.get("url")}


@router.get("/stories")
def stories(
    me: Me = CurrentUser, db: Session = Depends(get_db),
    thema: str | None = None, nur_ungelesen: bool = False,
    stunden: int | None = Query(None, ge=1, le=24 * 7),
    limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0),
):
    """Artikel derselben Meldung als eine Karte. Rang = bester Artikel mal
    Quellenzahl-Bonus; gelesen, wenn alle Artikel gelesen sind."""
    if thema and thema not in lt.THEMEN:
        raise HTTPException(422, f"unbekanntes Thema: {thema}")
    kandidaten, schalter = _kandidaten(db, me.sub, stunden)
    gruppen: dict[int | str, list] = {}
    for k in kandidaten:
        gruppen.setdefault(k[0].story_id or f"a{k[0].engine_id}", []).append(k)
    story_ids = [s for s in gruppen if isinstance(s, int)]
    stories_db = {s.id: s for s in db.query(EngineStory).filter(EngineStory.id.in_(story_ids)).all()} if story_ids else {}
    karten = []
    for schluessel, glieder in gruppen.items():
        themen = sorted({t for g in glieder for t in g[2]})
        if not _sichtbar(themen, schalter, thema):
            continue
        gelesen = all(g[4] and g[4].read for g in glieder)
        if nur_ungelesen and gelesen:
            continue
        glieder.sort(key=lambda g: g[3].wert, reverse=True)
        quellen = len({g[1].name for g in glieder})
        rang = glieder[0][3].wert * (1 + 0.15 * (quellen - 1))
        story = stories_db.get(schluessel) if isinstance(schluessel, int) else None
        haupt = glieder[0][0]
        karten.append({
            "story_id": schluessel if isinstance(schluessel, int) else None,
            "titel": story.titel if story else haupt.title,
            "kurztext": (story.kurztext if story else None) or haupt.summary,
            "themen": themen,
            "wohnort": next((g[0].wohnort for g in glieder if lt.WOHNORT and g[0].wohnort == lt.WOHNORT),
                            glieder[0][0].wohnort),
            "quellen_zahl": quellen, "rang": round(rang, 3), "warum": glieder[0][3].warum,
            "gelesen": gelesen,
            "artikel": [_artikel_out(*g) for g in glieder],
        })
    karten.sort(key=lambda k: k["rang"], reverse=True)
    return {"stories": karten[offset:offset + limit], "gesamt": len(karten)}


class ZustandPatch(BaseModel):
    gelesen: bool | None = None
    gemerkt: bool | None = None
    daumen: int | None = Field(None, ge=-1, le=1)


def _zustand_setzen(db: Session, sub: str, item: FeedItem, quelle: str, body: ZustandPatch,
                    lernen: bool = True) -> UserItemState:
    frage = db.query(UserItemState).filter(UserItemState.sub == sub, UserItemState.item_id == item.id)
    z = frage.one_or_none()
    if z is None:
        _anlegen_falls_fehlt(db, UserItemState, sub=sub, item_id=item.id,
                             read=False, bookmarked=False, daumen=0)
        z = frage.one()
    p = profil_von(db, sub)
    themen = lt.themen_von(item.themen)
    if body.gelesen is not None:
        if body.gelesen and not z.read:
            z.read = True
            z.read_at = datetime.now(timezone.utc)
            if lernen:
                p.gewichte_json = lt.lerne(p.gewichte_json, themen, quelle, lt.SCHRITT_GELESEN)
        elif not body.gelesen:
            z.read = False
            z.read_at = None
    if body.gemerkt is not None:
        z.bookmarked = body.gemerkt
    if body.daumen is not None and body.daumen != (z.daumen or 0):
        # Den alten Daumen zuruecknehmen, dann den neuen anwenden: hoch-dann-runter
        # soll genau "runter" ergeben, nicht beides addiert.
        alt = z.daumen or 0
        rueck = -(lt.SCHRITT_HOCH if alt > 0 else lt.SCHRITT_RUNTER if alt < 0 else 0.0)
        neu = lt.SCHRITT_HOCH if body.daumen > 0 else lt.SCHRITT_RUNTER if body.daumen < 0 else 0.0
        p.gewichte_json = lt.lerne(p.gewichte_json, themen, quelle, rueck + neu)
        z.daumen = body.daumen
    return z


def _quelle(db: Session, item: FeedItem) -> str:
    q = db.get(FeedSource, item.source_id)
    return q.name if q else ""


@router.post("/artikel/{article_id}/zustand")
def artikel_zustand(article_id: int, body: ZustandPatch, me: Me = CurrentUser,
                    db: Session = Depends(get_db)):
    item = db.query(FeedItem).filter(FeedItem.engine_id == article_id).one_or_none()
    if item is None:
        raise HTTPException(404, "Artikel nicht gefunden")
    z = _zustand_setzen(db, me.sub, item, _quelle(db, item), body)
    db.commit()
    return {"id": item.engine_id, "gelesen": bool(z.read), "gemerkt": bool(z.bookmarked),
            "daumen": z.daumen or 0}


@router.post("/stories/{story_id}/zustand")
def story_zustand(story_id: int, body: ZustandPatch, me: Me = CurrentUser,
                  db: Session = Depends(get_db)):
    """Gelesen/gemerkt fuer alle Artikel der Story; ein Daumen zaehlt einmal
    (am Hauptartikel), sonst lernte eine Story mit fuenf Quellen fuenffach."""
    artikel = db.query(FeedItem).filter(FeedItem.story_id == story_id,
                                        FeedItem.engine_id.isnot(None)).all()
    if not artikel:
        raise HTTPException(404, "Story nicht gefunden")
    artikel.sort(key=lambda a: a.grundwert or 0, reverse=True)
    ohne_daumen = ZustandPatch(gelesen=body.gelesen, gemerkt=body.gemerkt)
    if body.daumen is not None:
        # Der Hauptartikel kann wechseln (neue Quelle mit hoeherem Grundwert).
        # Ein Daumen, der noch an einem frueheren Hauptartikel haengt, wird hier
        # einmal zurueckgenommen; sonst bliebe er nach "entfernen" stehen und
        # ein neuer Daumen zaehlte doppelt. Je Story gilt genau eine Stimme.
        for item in artikel[1:]:
            z = db.query(UserItemState).filter(UserItemState.sub == me.sub,
                                               UserItemState.item_id == item.id).one_or_none()
            if z is not None and (z.daumen or 0) != 0:
                _zustand_setzen(db, me.sub, item, _quelle(db, item), ZustandPatch(daumen=0))
    for i, item in enumerate(artikel):
        _zustand_setzen(db, me.sub, item, _quelle(db, item), body if i == 0 else ohne_daumen,
                        lernen=i == 0)
        if i == 0:
            db.flush()
    db.commit()
    return {"story_id": story_id, "artikel": len(artikel)}
