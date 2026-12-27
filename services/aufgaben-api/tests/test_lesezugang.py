"""Nur lesender Dienst-Zugang fuer life-ops (app/lesezugang.py)."""
from datetime import date, timedelta

import pytest

from app.config import settings
from app.schemas import BERLIN
from tests.conftest import token_fuer

TOKEN = "lese-token-nur-fuer-die-testsuite"


@pytest.fixture
def zugang(monkeypatch):
    monkeypatch.setattr(settings, "lesezugang_token", TOKEN)
    monkeypatch.setattr(settings, "lesezugang_sub", "nutzer-eins")


def _heute() -> date:
    from datetime import datetime
    return datetime.now(BERLIN).date()


def _neu(client, kopf, titel, **felder):
    r = client.post("/api/aufgaben", json={"titel": titel, **felder}, headers=kopf)
    assert r.status_code in (200, 201), r.text
    return r.json()


def _lesen(client, **kopf):
    return client.get("/intern/heute", headers={"X-Dienst-Token": TOKEN, **kopf})


def test_ohne_konfiguration_gibt_es_die_route_nicht(client):
    assert client.get("/intern/heute", headers={"X-Dienst-Token": "irgendwas"}).status_code == 404


def test_falsches_oder_fehlendes_token(client, zugang):
    assert client.get("/intern/heute").status_code == 401
    assert client.get("/intern/heute", headers={"X-Dienst-Token": TOKEN + "x"}).status_code == 401


def test_ueber_den_proxy_auch_mit_token_404(client, zugang):
    assert _lesen(client, **{"X-Forwarded-For": "192.0.2.10"}).status_code == 404


def test_nutzer_jwt_reicht_nicht(client, zugang, kopf):
    assert client.get("/intern/heute", headers=kopf).status_code == 401


def test_liefert_nur_faellige_offene_des_festen_kontos(client, zugang, kopf):
    heute = _heute()
    ueber = _neu(client, kopf, "Ueberfaellig", faellig=(heute - timedelta(days=2)).isoformat(),
                 notiz="privat")
    _neu(client, kopf, "Heute faellig", faellig=heute.isoformat(), prioritaet="hoch")
    _neu(client, kopf, "Heute geplant", tag=heute.isoformat())
    _neu(client, kopf, "Naechste Woche", faellig=(heute + timedelta(days=7)).isoformat())
    _neu(client, kopf, "Ohne Datum")
    erledigt = _neu(client, kopf, "Schon erledigt", faellig=heute.isoformat())
    assert client.post(f"/api/aufgaben/{erledigt['id']}/erledigt", headers=kopf).status_code == 200
    _neu(client, kopf, "Wartet", faellig=heute.isoformat(),
         wartet_bis=(heute + timedelta(days=3)).isoformat())
    fremd = {"Authorization": f"Bearer {token_fuer('nutzer-zwei')}"}
    _neu(client, fremd, "Fremdes Konto", faellig=heute.isoformat())

    r = _lesen(client)
    assert r.status_code == 200, r.text
    daten = r.json()
    titel = [a["titel"] for a in daten["aufgaben"]]
    assert titel == ["Ueberfaellig", "Heute faellig", "Heute geplant"]
    assert daten["anzahl"] == 3
    assert daten["aufgaben"][0]["ueberfaellig"] is True
    assert daten["aufgaben"][1]["ueberfaellig"] is False
    # Keine Notiz in der Antwort, nur die festen Felder.
    assert set(daten["aufgaben"][0]) == {"id", "titel", "faellig", "tag", "prioritaet", "projekt", "ueberfaellig"}
    assert daten["aufgaben"][0]["id"] == ueber["id"]


def test_voraus_tage(client, zugang, kopf):
    heute = _heute()
    _neu(client, kopf, "Morgen", faellig=(heute + timedelta(days=1)).isoformat())
    assert _lesen(client).json()["anzahl"] == 0
    r = client.get("/intern/heute?voraus_tage=1", headers={"X-Dienst-Token": TOKEN})
    assert [a["titel"] for a in r.json()["aufgaben"]] == ["Morgen"]
    assert client.get("/intern/heute?voraus_tage=30", headers={"X-Dienst-Token": TOKEN}).status_code == 422
