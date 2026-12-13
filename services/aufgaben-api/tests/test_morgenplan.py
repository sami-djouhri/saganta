"""Morgenplan (app/morgenplan.py): morgens bekommt das Dringende eine Zeit, der Rest bleibt Vorschlag."""
from datetime import date, datetime

import httpx
import pytest

from app import kalender, morgenplan
from app.config import settings

from test_kalender import _neu, kal  # noqa: F401

FRUEH = datetime(2026, 11, 24, 6, 45, tzinfo=morgenplan.BERLIN)


@pytest.fixture(autouse=True)
def an(monkeypatch):
    monkeypatch.setattr(settings, "morgenplan", True)
    morgenplan.vergessen()
    yield
    morgenplan.vergessen()


def _antwort(kw):
    return {"suggestions": [
        {"todo_id": a["id"], "title": a["title"], "start": "2026-11-24T09:00:00",
         "end": "2026-11-24T09:30:00", "minutes": 30}
        for a in kw["json"]["aufgaben"]
    ], "deferred": []}


DRINGEND = {"prioritaet": "hoch", "faellig": "2026-11-24"}


def test_legt_dringendes_fest_und_meldet_dem_kalender(kal, client, kopf):  # noqa: F811
    gesehen, antworten = kal
    antworten[("POST", "/api/assistant/vorschlag")] = _antwort
    antworten[("PUT", "/api/aufgaben/belegungen")] = {}
    a = _neu(client, kopf, titel="Steuer ablegen", dauer_min=30, **DRINGEND)
    assert morgenplan.lauf(FRUEH) == {"nutzer-eins": 1}
    stand = client.get(f"/api/aufgaben/{a['id']}", headers=kopf).json()
    assert stand["tag"] == "2026-11-24" and stand["start"].startswith("2026-11-24T09:00")
    pfade = [p for _, p, _, _ in gesehen]
    assert "/api/assistant/vorschlag" in pfade
    assert len(pfade) >= 2  # dazu die Meldung der Zeiten an den Kalender


def test_einmal_je_tag(kal, client, kopf):  # noqa: F811
    gesehen, antworten = kal
    antworten[("POST", "/api/assistant/vorschlag")] = {"suggestions": [], "deferred": []}
    _neu(client, kopf, titel="Irgendwas", **DRINGEND)
    morgenplan.lauf(FRUEH)
    vorher = len(gesehen)
    assert morgenplan.lauf(FRUEH.replace(hour=9)) == {}
    assert len(gesehen) == vorher


def test_ausserhalb_des_fensters_nichts(kal, client, kopf):  # noqa: F811
    gesehen, _ = kal
    _neu(client, kopf, titel="Irgendwas", **DRINGEND)
    gesehen.clear()  # das Anlegen meldet seine Frist (seit 2026-12-13), der Morgenplan nichts
    assert morgenplan.lauf(FRUEH.replace(hour=5)) == {}
    assert morgenplan.lauf(FRUEH.replace(hour=13)) == {}
    assert gesehen == []


def test_abgeschaltet_nichts(kal, client, kopf, monkeypatch):  # noqa: F811
    gesehen, _ = kal
    monkeypatch.setattr(settings, "morgenplan", False)
    _neu(client, kopf, titel="Irgendwas", **DRINGEND)
    gesehen.clear()  # das Anlegen meldet seine Frist (seit 2026-12-13), der Morgenplan nichts
    assert morgenplan.lauf(FRUEH) == {}
    assert gesehen == []


def test_kalender_weg_versucht_es_wieder(kal, client, kopf):  # noqa: F811
    gesehen, antworten = kal
    antworten[("POST", "/api/assistant/vorschlag")] = kalender.KalenderNichtErreichbar("weg")
    _neu(client, kopf, titel="Irgendwas", **DRINGEND)
    assert morgenplan.lauf(FRUEH) == {}
    antworten[("POST", "/api/assistant/vorschlag")] = {"suggestions": [], "deferred": []}
    assert morgenplan.lauf(FRUEH.replace(minute=50)) == {"nutzer-eins": 0}


def test_ohne_offene_aufgaben_kein_aufruf(kal, client):  # noqa: F811
    gesehen, _ = kal
    assert morgenplan.lauf(FRUEH) == {}
    assert gesehen == []


def test_nur_dringendes_wird_festgelegt_der_rest_bleibt_vorschlag(kal, client, kopf):  # noqa: F811
    gesehen, antworten = kal
    antworten[("POST", "/api/assistant/vorschlag")] = _antwort
    dringend = _neu(client, kopf, titel="Frist heute", **DRINGEND)
    ueberfaellig = _neu(client, kopf, titel="Frist gestern", prioritaet="hoch", faellig="2026-11-20")
    mittel = _neu(client, kopf, titel="Mittel heute", prioritaet="mittel", faellig="2026-11-24")
    vorrat = _neu(client, kopf, titel="Hoch ohne Frist", prioritaet="hoch")
    assert morgenplan.lauf(FRUEH) == {"nutzer-eins": 2}
    anfrage = next(kw["json"] for m, p, kw, _ in gesehen if p == "/api/assistant/vorschlag")
    assert {a["id"] for a in anfrage["aufgaben"]} == {dringend["id"], ueberfaellig["id"]}
    for a in (mittel, vorrat):
        assert client.get(f"/api/aufgaben/{a['id']}", headers=kopf).json()["start"] is None


def test_nichts_dringendes_kein_aufruf_am_kalender(kal, client, kopf):  # noqa: F811
    gesehen, _ = kal
    _neu(client, kopf, titel="Irgendwann", prioritaet="hoch")
    assert morgenplan.lauf(FRUEH) == {"nutzer-eins": 0}
    assert gesehen == []
