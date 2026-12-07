from collections.abc import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args, future=True)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_conn, _connection_record):
    """WAL + FK-Enforcement + busy_timeout fuer SQLite (No-op bei anderen Backends)."""
    if not settings.database_url.startswith("sqlite"):
        return
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


# Tabellen, deren Modell entfernt wurde. ``audit_log`` wurde nie beschrieben.
STILLGELEGTE_TABELLEN: tuple[str, ...] = ("audit_log",)


def stillgelegte_tabellen_entfernen() -> None:
    """Loescht stillgelegte Tabellen, aber nur, solange sie leer sind.

    Traegt eine doch Zeilen, bleibt sie stehen und ``ungedeckte_live_tabellen``
    meldet sie beim naechsten Loeschlauf, statt dass Daten still verschwinden.
    """
    vorhanden = set(inspect(engine).get_table_names())
    with engine.begin() as conn:
        for tabelle in STILLGELEGTE_TABELLEN:
            if tabelle not in vorhanden:
                continue
            if conn.execute(text(f"SELECT COUNT(*) FROM {tabelle}")).scalar():
                continue
            conn.execute(text(f"DROP TABLE {tabelle}"))


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
