"""Zaehler vom Dienst (Aufgabe b8f4adb0): Alle, Offen, Angeheftet, Heute ueber den
ganzen Bestand und mit denselben Filtern wie die Liste; dazu die Listenfilter
``nur_offen`` und ``geaendert_ab``, damit Knopf und Zahl dasselbe meinen."""

from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from app import aufgaben_stand
from app.config import settings
from app.db import SessionLocal
from app.models import Notiz


def _notiz(client, kopf, titel, **mehr):
    r = client.post("/api/notizen", json={"titel": titel, "inhalt": titel, **mehr}, headers=kopf)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _aufgabe(client, kopf, nid, ref):
    r = client.post(f"/api/notizen/{nid}/verknuepfungen", json={"typ": "aufgabe", "ref": ref, "label": ref}, headers=kopf)
    assert r.status_code in (200, 201), r.text


def _gestern(nid):
    with SessionLocal() as db:
        n = db.get(Notiz, nid)
        n.geaendert_am = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=2)
        db.commit()


def test_zaehler_ueber_den_bestand_nicht_ueber_den_deckel(client, kopf, monkeypatch):
    monkeypatch.setattr(settings, "aufgaben_api_url", "http://aufgaben.invalid")
    monkeypatch.setattr(aufgaben_stand, "_abrufen", lambda sub, ids: {i: i.endswith("erledigt") for i in ids})
    ids = [_notiz(client, kopf, f"N{i}") for i in range(6)]
    client.patch(f"/api/notizen/{ids[0]}", json={"angeheftet": True}, headers=kopf)
    _aufgabe(client, kopf, ids[1], "a-offen")
    _aufgabe(client, kopf, ids[2], "b-erledigt")
    _aufgabe(client, kopf, ids[3], "c-offen")
    _aufgabe(client, kopf, ids[3], "d-erledigt")
    _gestern(ids[4])
    _gestern(ids[5])

    heute_ab = quote(datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).isoformat())
    z = client.get(f"/api/notizen/zaehler?heute_ab={heute_ab}", headers=kopf).json()
    assert z == {"alle": 6, "offen": 2, "angeheftet": 1, "heute": 4}

    # Die Liste mit Deckel 2 zeigt zwei, der Zaehler bleibt bei sechs.
    assert len(client.get("/api/notizen?limit=2", headers=kopf).json()) == 2

    # Knopf „Offen“: nur die zwei mit offener Aufgabe, in Listenform.
    offen = client.get("/api/notizen?nur_offen=true", headers=kopf).json()
    assert sorted(n["id"] for n in offen) == sorted([ids[1], ids[3]])
    # Knopf „Heute“: die vier von heute.
    heute = client.get(f"/api/notizen?geaendert_ab={heute_ab}", headers=kopf).json()
    assert sorted(n["id"] for n in heute) == sorted(ids[:4])


def test_zaehler_folgt_dem_filter_der_liste(client, kopf, monkeypatch):
    monkeypatch.setattr(settings, "aufgaben_api_url", "")
    buch = client.post("/api/notizbuecher", json={"name": "Garten"}, headers=kopf).json()["id"]
    _notiz(client, kopf, "Tomaten", notizbuch_id=buch, tags=["beet"])
    _notiz(client, kopf, "Gurken", notizbuch_id=buch)
    _notiz(client, kopf, "Steuer")
    z = client.get(f"/api/notizen/zaehler?notizbuch_id={buch}", headers=kopf).json()
    assert z["alle"] == 2
    assert client.get("/api/notizen/zaehler?tag=beet", headers=kopf).json()["alle"] == 1
    assert client.get("/api/notizen/zaehler?q=Steuer", headers=kopf).json()["alle"] == 1
    # Keine Notiz mit Aufgabe: 0 Offene, ohne einen Aufruf. „Heute“ ohne Tagesbeginn bleibt unbekannt.
    assert z["offen"] == 0 and z["heute"] is None


def test_nur_offen_bei_unbekanntem_stand_ist_leer_statt_alles(client, kopf, monkeypatch):
    monkeypatch.setattr(settings, "aufgaben_api_url", "http://aufgaben.invalid")
    monkeypatch.setattr(aufgaben_stand, "_abrufen", lambda sub, ids: None)
    nid = _notiz(client, kopf, "Heizung")
    _aufgabe(client, kopf, nid, "a1")
    assert client.get("/api/notizen?nur_offen=true", headers=kopf).json() == []
    assert client.get("/api/notizen/zaehler", headers=kopf).json()["offen"] is None
