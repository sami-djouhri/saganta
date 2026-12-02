"""Stillgelegte Tabellen fallen beim Start nur, solange sie leer sind."""

import os
import tempfile

from sqlalchemy import create_engine, inspect, text

from app import db as db_modul
from app import models  # noqa: F401  (fuellt Base.metadata)


def _engine():
    pfad = os.path.join(tempfile.mkdtemp(prefix="shell-test-"), "t.db")
    return create_engine(f"sqlite:///{pfad}", future=True)


def test_leere_tabelle_faellt(monkeypatch):
    engine = _engine()
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE audit_log (id INTEGER PRIMARY KEY)"))
    monkeypatch.setattr(db_modul, "engine", engine)

    db_modul.stillgelegte_tabellen_entfernen()
    db_modul.stillgelegte_tabellen_entfernen()  # zweiter Lauf ohne Tabelle

    assert "audit_log" not in inspect(engine).get_table_names()


def test_tabelle_mit_zeilen_bleibt(monkeypatch):
    engine = _engine()
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE audit_log (id INTEGER PRIMARY KEY)"))
        conn.execute(text("INSERT INTO audit_log (id) VALUES (1)"))
    monkeypatch.setattr(db_modul, "engine", engine)

    db_modul.stillgelegte_tabellen_entfernen()

    assert "audit_log" in inspect(engine).get_table_names()


def test_modelle_kennen_die_stillgelegten_tabellen_nicht():
    assert not set(db_modul.STILLGELEGTE_TABELLEN) & set(db_modul.Base.metadata.tables)
