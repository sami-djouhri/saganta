"""Artikel-Ingest in den globalen `feed_items`-Pool.

Seit 2026-11-28 (`artikel_quelle = engine`) aus der Engine `nachrichten` ueber
deren Lesevertrag `/api/saganta/meldungen`: die Engine nimmt Nachrichten,
Saganta News baut daraus Leseansicht und Briefing. Je Engine-Quelle eine
`FeedSource` mit Slug `engine-<name>`, damit Briefing-Auswahl und
Quellen-Abwahl weiter am Slug haengen.

Der alte Weg (`artikel_quelle = feeds`) pollt die eigenen FeedSources per
feedparser und bleibt nur als Rueckweg. In-Process asyncio-Loop statt externem
Cron: sauberes Lifecycle mit dem Service.
"""
import asyncio
import base64
import json
import re
from datetime import datetime, timedelta, timezone
from time import struct_time

import feedparser
import httpx
import structlog
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal
from .errors import describe
from .models import EngineStory, FeedItem, FeedSource

log = structlog.get_logger()


def _to_utc(parsed: struct_time | None) -> datetime | None:
    if not parsed:
        return None
    try:
        # feedparser liefert struct_time in UTC (published_parsed/updated_parsed)
        return datetime(*parsed[:6], tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def seed_sources(db: Session) -> int:
    """Ergänzt fehlende Default-/SEED_FEEDS-Quellen (idempotent, per slug).

    Bewusst additiv statt „nur bei leerer DB": so wächst das kuratierte Feed-Set
    beim Deploy mit, ohne bereits vorhandene Quellen (inkl. Nutzer-Deaktivierungen)
    anzufassen. Vorhandene slugs bleiben unberührt.
    """
    existing = {slug for (slug,) in db.query(FeedSource.slug).all()}
    added = 0
    for s in settings.effective_seed_feeds():
        if s["slug"] in existing:
            continue
        db.add(FeedSource(slug=s["slug"], name=s["name"], feed_url=s["feed_url"]))
        added += 1
    if added:
        db.commit()
        log.info("news.seed", added=added)
    return added


async def poll_source(db: Session, source: FeedSource) -> int:
    """Holt einen Feed, speichert neue Items (skip bei Dedup-Konflikt). Gibt #neu zurück."""
    new_items = 0
    try:
        async with httpx.AsyncClient(timeout=settings.feed_fetch_timeout) as client:
            resp = await client.get(source.feed_url, follow_redirects=True)
        resp.raise_for_status()
        parsed = feedparser.parse(resp.content)

        seen: set[str] = {
            g for (g,) in db.query(FeedItem.guid).filter(FeedItem.source_id == source.id).all()
        }

        for entry in parsed.entries:
            guid = (entry.get("id") or entry.get("link") or "")[:500]
            if not guid or guid in seen:
                continue
            seen.add(guid)
            published = _to_utc(
                entry.get("published_parsed") or entry.get("updated_parsed")
            )
            db.add(
                FeedItem(
                    source_id=source.id,
                    guid=guid,
                    title=(entry.get("title") or "(ohne Titel)")[:500],
                    link=(entry.get("link") or "")[:1000],
                    summary=entry.get("summary"),
                    author=(entry.get("author") or None),
                    published_at=published,
                )
            )
            new_items += 1

        source.last_polled_at = datetime.now(timezone.utc)
        source.last_error = None
        db.commit()
        log.info("news.poll.ok", source=source.slug, new=new_items)
    except Exception as exc:  # eine kaputte Quelle darf den Loop nicht killen
        db.rollback()
        source.last_polled_at = datetime.now(timezone.utc)
        # describe() statt str(exc): Netzwerkfehler haben sonst einen leeren Text,
        # und ein leerer last_error ist falsy = nicht von "gesund" unterscheidbar.
        source.last_error = describe(exc, limit=300)
        db.commit()
        log.warning("news.poll.error", source=source.slug, error=describe(exc))
    return new_items


async def poll_all() -> int:
    db = SessionLocal()
    try:
        sources = db.query(FeedSource).filter(FeedSource.enabled.is_(True)).all()
        total = 0
        for source in sources:
            total += await poll_source(db, source)
        return total
    finally:
        db.close()


# ── Engine ────────────────────────────────────────────────────────────

def _zeit(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        t = datetime.fromisoformat(text)
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def engine_slug(quelle: str) -> str:
    """`engine-` plus Quellname in Kleinbuchstaben, nur [a-z0-9-], hoechstens
    64 Zeichen (Spaltenbreite). Umlaute werden umschrieben, nicht verworfen,
    sonst fielen „Süddeutsche“ und „Sddeutsche“ zusammen."""
    flach = (quelle or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        flach = flach.replace(a, b)
    flach = re.sub(r"[^a-z0-9]+", "-", flach).strip("-") or "unbenannt"
    return f"engine-{flach}"[:64]


def uebernehmen(db: Session, antwort: dict, quellen: dict[str, FeedSource]) -> tuple[int, int]:
    """Eine Seite des Lesevertrags in den Pool schreiben (neu oder aktualisiert).
    Gibt (neu, geaendert) zurueck. Commit macht der Aufrufer."""
    neu = geaendert = 0
    ids = [a["id"] for a in antwort.get("artikel", [])]
    vorhanden = {i.engine_id: i for i in db.query(FeedItem).filter(FeedItem.engine_id.in_(ids)).all()} if ids else {}
    for a in antwort.get("artikel", []):
        slug = engine_slug(a.get("quelle") or "")
        quelle = quellen.get(slug)
        if quelle is None:
            quelle = db.query(FeedSource).filter(FeedSource.slug == slug).one_or_none()
            if quelle is None:
                quelle = FeedSource(slug=slug, name=(a.get("quelle") or slug)[:120],
                                    feed_url=f"{settings.nachrichten_url}/api/saganta/meldungen")
                db.add(quelle)
                db.flush()
            quellen[slug] = quelle
        werte = dict(
            source_id=quelle.id,
            title=(a.get("titel_rein") or a.get("titel") or "(ohne Titel)")[:500],
            link=(a.get("url") or "")[:1000],
            summary=a.get("kurztext"),
            author=(a.get("medium") or None),
            published_at=_zeit(a.get("erschienen")),
            themen=json.dumps(a.get("themen") or [], ensure_ascii=False),
            wohnort=a.get("wohnort"),
            story_id=a.get("story_id"),
            grundwert=float(a.get("grundwert") or 0),
            bezahlartikel=bool(a.get("bezahlartikel")),
        )
        item = vorhanden.get(a["id"])
        if item is None:
            item = FeedItem(engine_id=a["id"], guid=f"engine:{a['id']}",
                            fetched_at=_zeit(a.get("abgeholt")) or datetime.now(timezone.utc), **werte)
            db.add(item)
            vorhanden[a["id"]] = item
            neu += 1
        else:
            if any(getattr(item, k) != v for k, v in werte.items() if k != "published_at"):
                geaendert += 1
            for k, v in werte.items():
                setattr(item, k, v)
    for s in antwort.get("stories", []):
        story = db.get(EngineStory, s["id"]) or EngineStory(id=s["id"])
        story.titel = (s.get("titel") or "")[:300]
        story.kurztext = s.get("kurztext")
        story.quellen_zahl = int(s.get("quellen_zahl") or 1)
        story.gravierend = bool(s.get("gravierend"))
        story.hinter_schranke = bool(s.get("hinter_schranke"))
        story.zuletzt = _zeit(s.get("zuletzt"))
        if s.get("zentroid"):
            try:
                story.zentroid = base64.b64decode(s["zentroid"])
            except (ValueError, TypeError):
                pass  # ein kaputter Zentroid kostet nur die Wiederholungssperre
        db.add(story)
    # Dieselbe Story steht auf mehreren Seiten des Vertrags. Ohne flush sieht
    # `db.get` den noch ungeschriebenen Eintrag der Vorseite nicht (autoflush ist
    # aus), legt ihn ein zweites Mal an, und der Commit scheitert am Schluessel.
    db.flush()
    return neu, geaendert


async def poll_engine(stunden: int | None = None) -> int:
    """Holt das Fenster seitenweise aus der Engine. Beim ersten Lauf (noch kein
    Engine-Artikel im Pool) das laengere Fenster. Gibt die Zahl neuer Artikel
    zurueck; ein Fehler bricht den Lauf ab, ohne Halbes zu committen."""
    db = SessionLocal()
    try:
        if stunden is None:
            leer = db.query(FeedItem.id).filter(FeedItem.engine_id.isnot(None)).first() is None
            stunden = settings.engine_erstes_fenster_stunden if leer else settings.engine_fenster_stunden
        seit = (datetime.now(timezone.utc) - timedelta(hours=stunden)).isoformat()
        quellen: dict[str, FeedSource] = {}
        neu = geaendert = 0
        offset, limit = 0, 500
        async with httpx.AsyncClient(timeout=settings.engine_timeout) as client:
            while True:
                r = await client.get(f"{settings.nachrichten_url}/api/saganta/meldungen",
                                     params={"seit": seit, "limit": limit, "offset": offset})
                r.raise_for_status()
                antwort = r.json()
                n, g = uebernehmen(db, antwort, quellen)
                neu, geaendert = neu + n, geaendert + g
                offset += limit
                if offset >= int(antwort.get("gesamt") or 0):
                    break
        db.commit()
        log.info("news.engine.ok", stunden=stunden, neu=neu, geaendert=geaendert)
        return neu
    except Exception as exc:
        db.rollback()
        log.warning("news.engine.error", error=describe(exc))
        return 0
    finally:
        db.close()


async def poll_loop() -> None:
    log.info("news.poll_loop.start", interval=settings.poll_interval_seconds,
             quelle=settings.artikel_quelle)
    while True:
        try:
            if settings.artikel_quelle == "feeds":
                await poll_all()
            else:
                await poll_engine()
        except Exception as exc:  # Loop-Backstop
            log.error("news.poll_loop.error", error=str(exc)[:200])
        await asyncio.sleep(settings.poll_interval_seconds)
