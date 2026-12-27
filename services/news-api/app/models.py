from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class FeedSource(Base):
    """Globale News-Quelle (RSS/Atom). Geteilt über alle User."""

    __tablename__ = "feed_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    feed_url: Mapped[str] = mapped_column(String(500))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    last_polled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class FeedItem(Base):
    """Globaler, deduplizierter Artikel. Kein sub: geteilt über alle User."""

    __tablename__ = "feed_items"
    __table_args__ = (UniqueConstraint("source_id", "guid", name="uq_item_source_guid"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("feed_sources.id"), index=True)
    guid: Mapped[str] = mapped_column(String(500))  # entry.id or entry.link (Dedup-Key)
    title: Mapped[str] = mapped_column(String(500))
    link: Mapped[str] = mapped_column(String(1000))
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    author: Mapped[str | None] = mapped_column(String(200), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    engine_id: Mapped[int | None] = mapped_column(Integer, nullable=True, unique=True, index=True)
    themen: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON-Liste
    wohnort: Mapped[str | None] = mapped_column(String(60), nullable=True)
    story_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    grundwert: Mapped[float | None] = mapped_column(Float, nullable=True)
    bezahlartikel: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


class EngineStory(Base):
    """Story der Engine (Artikel derselben Meldung), global wie die Artikel."""

    __tablename__ = "engine_stories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)  # Story-ID der Engine
    titel: Mapped[str] = mapped_column(String(300))
    kurztext: Mapped[str | None] = mapped_column(Text, nullable=True)
    quellen_zahl: Mapped[int] = mapped_column(Integer, default=1)
    gravierend: Mapped[bool] = mapped_column(Boolean, default=False)
    hinter_schranke: Mapped[bool] = mapped_column(Boolean, default=False)
    zuletzt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Zentroid der Engine (float32-Bytes), fuer die Wiederholungssperre im Briefing.
    zentroid: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    geholt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class UserItemState(Base):
    """Per-User Read-/Bookmark-State. sub-gescoped: privat pro Familienmitglied."""

    __tablename__ = "user_item_state"

    sub: Mapped[str] = mapped_column(String(128), primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("feed_items.id"), primary_key=True)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    bookmarked: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    daumen: Mapped[int] = mapped_column(Integer, default=0)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class LeserProfil(Base):
    """Profil der Leseansicht je Konto (2026-11-28, vorher in der Engine):
    Themen-Schalter fuer App und Briefing, gelernte Gewichte, Briefing-Zeiten."""

    __tablename__ = "leser_profile"

    sub: Mapped[str] = mapped_column(String(128), primary_key=True)
    themen_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    gewichte_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    im_haushalt: Mapped[bool] = mapped_column(Boolean, default=True)
    briefing_minuten: Mapped[int] = mapped_column(Integer, default=3)
    briefing_zeiten_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
