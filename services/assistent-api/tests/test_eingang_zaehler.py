"""Zaehler am Sprach-Eingang: je Satz genau eine Reihe, nie der Text."""
import asyncio

import pytest
from fastapi import HTTPException

from app import aktionen, routes


def wert(ergebnis, ziel):
    return routes.EINGANG.labels(ergebnis, ziel)._value.get()


def sprechen(text):
    return asyncio.run(routes.sprach_eingang(routes.EingangIn(text=text, schluessel="probe-0001"), me=None))


def test_reihen_ab_start_da():
    namen = {(s.labels["ergebnis"], s.labels["ziel"])
             for m in routes.EINGANG.collect() for s in m.samples if s.name.endswith("_total")}
    assert ("nachfrage", "-") in namen and ("nichts", "-") in namen
    assert {("geschrieben", z) for z in ("einkauf", "aufgabe", "notiz")} <= namen


def test_nachfrage_zaehlt():
    vor = wert("nachfrage", "-")
    assert sprechen("Fahrrad")["satz"] == "Wohin damit?"
    assert wert("nachfrage", "-") == vor + 1


def test_nichts_verstanden_zaehlt():
    vor = wert("nichts", "-")
    assert sprechen("...")["satz"] == "Ich habe nichts verstanden."
    assert wert("nichts", "-") == vor + 1


@pytest.fixture
def schreiben(monkeypatch):
    monkeypatch.setattr(routes, "rufer", lambda me: None)

    def setzen(fn):
        monkeypatch.setattr(aktionen, "ausfuehren", fn)
    return setzen


def test_geschrieben_zaehlt_mit_ziel(schreiben):
    async def gut(a, rufen):
        return {"aktion": a.aktion, "ids": ["1"], "satz": "ok", "rueckgaengig": None}
    schreiben(gut)
    vor, andere = wert("geschrieben", "einkauf"), wert("geschrieben", "notiz")
    assert sprechen("Milch auf die Liste")["geschrieben"] is True
    assert wert("geschrieben", "einkauf") == vor + 1
    assert wert("geschrieben", "notiz") == andere


def test_fehler_zaehlt_nicht_als_geschrieben(schreiben):
    async def kaputt(a, rufen):
        raise aktionen.AbrufFehler("weg")
    schreiben(kaputt)
    vor_f, vor_g = wert("fehler", "einkauf"), wert("geschrieben", "einkauf")
    with pytest.raises(HTTPException):
        sprechen("Milch auf die Liste")
    assert wert("fehler", "einkauf") == vor_f + 1
    assert wert("geschrieben", "einkauf") == vor_g
