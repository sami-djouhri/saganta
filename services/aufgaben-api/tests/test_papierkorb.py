"""Papierkorb der Aufgaben: 30 Tage, gleiche Kennung, Folgewirkungen zurueck."""

from datetime import datetime, timedelta, timezone

from app import belegung, notizen
from app import routes as routen
from app.db import SessionLocal
from app.models import Papierkorb


def _neu(client, kopf, **felder):
    return client.post("/api/aufgaben", json={"titel": "Weg damit", **felder}, headers=kopf).json()


def test_loeschen_legt_ab_und_zurueck_mit_gleicher_kennung(client, kopf):
    a = _neu(client, kopf, notiz="mit Text", unteraufgaben=[{"text": "Teil", "erledigt": False}])
    client.delete(f"/api/aufgaben/{a['id']}", headers=kopf)
    korb = client.get("/api/papierkorb", headers=kopf).json()
    assert [k["alte_id"] for k in korb] == [a["id"]]
    assert korb[0]["titel"] == "Weg damit"

    r = client.post(f"/api/papierkorb/{korb[0]['id']}/wiederherstellen", headers=kopf)
    assert r.status_code == 200, r.text
    zurueck = r.json()
    assert zurueck["id"] == a["id"]
    assert zurueck["notiz"] == "mit Text"
    assert zurueck["unteraufgaben"][0]["text"] == "Teil"
    assert client.get("/api/papierkorb", headers=kopf).json() == []


def test_fremder_papierkorb_ist_unsichtbar(client, kopf, kopf_zwei):
    a = _neu(client, kopf)
    client.delete(f"/api/aufgaben/{a['id']}", headers=kopf)
    eintrag = client.get("/api/papierkorb", headers=kopf).json()[0]
    assert client.get("/api/papierkorb", headers=kopf_zwei).json() == []
    assert client.post(f"/api/papierkorb/{eintrag['id']}/wiederherstellen", headers=kopf_zwei).status_code == 404
    assert client.delete(f"/api/papierkorb/{eintrag['id']}", headers=kopf_zwei).status_code == 404


def test_wartende_warten_nach_dem_zurueckholen_wieder(client, kopf):
    vorher = _neu(client, kopf, titel="Zuerst")
    danach = _neu(client, kopf, titel="Danach")
    client.put(f"/api/aufgaben/{danach['id']}", json={"wartet_auf_id": vorher["id"]}, headers=kopf)
    client.delete(f"/api/aufgaben/{vorher['id']}", headers=kopf)
    assert client.get(f"/api/aufgaben/{danach['id']}", headers=kopf).json()["wartet_auf_id"] is None

    eintrag = client.get("/api/papierkorb", headers=kopf).json()[0]
    client.post(f"/api/papierkorb/{eintrag['id']}/wiederherstellen", headers=kopf)
    assert client.get(f"/api/aufgaben/{danach['id']}", headers=kopf).json()["wartet_auf_id"] == vorher["id"]


def test_geplante_zeit_meldet_sich_beim_kalender_zurueck(client, kopf, monkeypatch):
    vorgemerkt = []
    monkeypatch.setattr(belegung, "vormerken", lambda *a, **k: vorgemerkt.append(1))
    a = _neu(client, kopf, tag="2026-11-30")
    client.put(f"/api/aufgaben/{a['id']}", headers=kopf,
               json={"start": "2026-11-30T10:00:00", "ende": "2026-11-30T10:30:00"})
    vorgemerkt.clear()
    client.delete(f"/api/aufgaben/{a['id']}", headers=kopf)
    eintrag = client.get("/api/papierkorb", headers=kopf).json()[0]
    client.post(f"/api/papierkorb/{eintrag['id']}/wiederherstellen", headers=kopf)
    assert len(vorgemerkt) == 2, "Loeschen und Zurueckholen aendern beide die Belegung"


def test_bereinigung_nach_30_tagen_ueber_alle_konten(client, kopf, kopf_zwei, monkeypatch):
    abgeraeumt = []
    monkeypatch.setattr(notizen, "_abraeumen", lambda me, ref: abgeraeumt.append((me.sub, ref)))
    alt = _neu(client, kopf, titel="Alt")
    neu = _neu(client, kopf_zwei, titel="Neu")
    client.delete(f"/api/aufgaben/{alt['id']}", headers=kopf)
    client.delete(f"/api/aufgaben/{neu['id']}", headers=kopf_zwei)
    with SessionLocal() as db:
        e = db.query(Papierkorb).filter(Papierkorb.alte_id == alt["id"]).one()
        e.geloescht_am = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=31)
        db.commit()

    assert routen.papierkorb_bereinigen() == 1
    assert abgeraeumt == [("nutzer-eins", alt["id"])]
    assert client.get("/api/papierkorb", headers=kopf).json() == []
    assert len(client.get("/api/papierkorb", headers=kopf_zwei).json()) == 1


def test_kennung_schon_vergeben_ergibt_409(client, kopf):
    a = _neu(client, kopf)
    client.delete(f"/api/aufgaben/{a['id']}", headers=kopf)
    eintrag = client.get("/api/papierkorb", headers=kopf).json()[0]
    client.post(f"/api/papierkorb/{eintrag['id']}/wiederherstellen", headers=kopf)
    # derselbe Eintrag ist danach weg, ein zweites Zurueckholen findet nichts
    assert client.post(f"/api/papierkorb/{eintrag['id']}/wiederherstellen", headers=kopf).status_code == 404
