"""Lebensdauer ``bis_erledigt``: abgelegt, sobald alle verknuepften Aufgaben erledigt sind."""
import pytest

from app import aufgaben_stand
from app.config import settings


@pytest.fixture
def erledigt(monkeypatch):
    """Ein Aufgaben-Dienst, dessen Stand der Test setzt: Kennung -> erledigt."""
    stand: dict[str, bool] = {}
    monkeypatch.setattr(settings, "aufgaben_api_url", "http://aufgaben.invalid")
    monkeypatch.setattr(aufgaben_stand, "_abrufen", lambda sub, ids: {i: stand[i] for i in ids if i in stand})
    return stand


def _notiz(client, kopf, refs, lebensdauer="bis_erledigt"):
    n = client.post("/api/notizen", json={"titel": "Zettel", "lebensdauer": lebensdauer}, headers=kopf).json()
    for r in refs:
        client.post(f"/api/notizen/{n['id']}/verknuepfungen",
                    json={"typ": "aufgabe", "ref": r, "label": r}, headers=kopf)
    return n["id"]


def _archiviert(client, kopf, nid):
    return client.get(f"/api/notizen/{nid}", headers=kopf).json()["archiviert"]


def test_letzte_erledigte_aufgabe_legt_ab(client, kopf, erledigt):
    nid = _notiz(client, kopf, ["a1", "a2"])
    erledigt.update(a1=True, a2=False)
    assert client.post("/api/notizen/aufgabe-erledigt?ref=a1", headers=kopf).json() == {"abgelegt": []}
    assert not _archiviert(client, kopf, nid)
    erledigt["a2"] = True
    assert client.post("/api/notizen/aufgabe-erledigt?ref=a2", headers=kopf).json() == {"abgelegt": [nid]}
    assert _archiviert(client, kopf, nid)
    # Aus der Liste raus, mit archivierte=true weiter da, Verknuepfungen bleiben.
    assert nid not in [n["id"] for n in client.get("/api/notizen", headers=kopf).json()]
    assert nid in [n["id"] for n in client.get("/api/notizen?archivierte=true", headers=kopf).json()]
    assert len(client.get(f"/api/notizen/{nid}", headers=kopf).json()["verknuepfungen"]) == 2


def test_dauerhaft_bleibt(client, kopf, erledigt):
    nid = _notiz(client, kopf, ["a1"], lebensdauer="dauerhaft")
    erledigt["a1"] = True
    assert client.post("/api/notizen/aufgabe-erledigt?ref=a1", headers=kopf).json() == {"abgelegt": []}
    assert not _archiviert(client, kopf, nid)


def test_geloeschte_aufgabe_ist_nicht_erledigt(client, kopf, erledigt):
    nid = _notiz(client, kopf, ["a1", "weg"])
    erledigt["a1"] = True
    client.post("/api/notizen/aufgabe-erledigt?ref=a1", headers=kopf)
    assert not _archiviert(client, kopf, nid)


def test_ohne_antwort_bleibt_alles(client, kopf, monkeypatch):
    monkeypatch.setattr(settings, "aufgaben_api_url", "http://aufgaben.invalid")
    monkeypatch.setattr(aufgaben_stand, "_abrufen", lambda sub, ids: None)
    nid = _notiz(client, kopf, ["a1"])
    client.post("/api/notizen/aufgabe-erledigt?ref=a1", headers=kopf)
    assert not _archiviert(client, kopf, nid)


def test_umstellen_legt_sofort_ab_wenn_schon_erledigt(client, kopf, erledigt):
    nid = _notiz(client, kopf, ["a1"], lebensdauer="dauerhaft")
    erledigt["a1"] = True
    antwort = client.patch(f"/api/notizen/{nid}", json={"lebensdauer": "bis_erledigt"}, headers=kopf).json()
    assert antwort["lebensdauer"] == "bis_erledigt" and antwort["archiviert"]


def test_fremdes_konto_legt_nichts_ab(client, kopf, kopf_zwei, erledigt):
    nid = _notiz(client, kopf, ["a1"])
    erledigt["a1"] = True
    assert client.post("/api/notizen/aufgabe-erledigt?ref=a1", headers=kopf_zwei).json() == {"abgelegt": []}
    assert not _archiviert(client, kopf, nid)


def test_papierkorb_behaelt_lebensdauer(client, kopf, erledigt):
    nid = _notiz(client, kopf, [])
    client.delete(f"/api/notizen/{nid}", headers=kopf)
    eintrag = client.get("/api/notizen/papierkorb/liste", headers=kopf).json()[0]
    zurueck = client.post(f"/api/notizen/papierkorb/{eintrag['id']}/wiederherstellen", headers=kopf).json()
    assert zurueck["lebensdauer"] == "bis_erledigt"


def test_unbekannte_lebensdauer_ist_422(client, kopf):
    assert client.post("/api/notizen", json={"titel": "x", "lebensdauer": "ewig"}, headers=kopf).status_code == 422
