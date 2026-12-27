"""Stand verknuepfter Aufgaben: Ringe in Liste und Notiz (Abruf ersetzt, kein Netz)."""
import pytest

from app import aufgaben_stand
from app.config import settings


@pytest.fixture
def aufgaben_dienst(monkeypatch):
    """Ein Aufgaben-Dienst mit a1 offen, a2 erledigt; a3 gibt es nicht."""
    gefragt = []

    def abrufen(sub, ids):
        gefragt.append((sub, list(ids)))
        return {i: e for i, e in {"a1": False, "a2": True}.items() if i in ids}

    monkeypatch.setattr(settings, "aufgaben_api_url", "http://aufgaben.invalid")
    monkeypatch.setattr(aufgaben_stand, "_abrufen", abrufen)
    return gefragt


def _notiz_mit_aufgaben(client, kopf, refs):
    n = client.post("/api/notizen", json={"titel": "Heizung", "inhalt": "x"}, headers=kopf).json()
    for r in refs:
        assert client.post(f"/api/notizen/{n['id']}/verknuepfungen",
                           json={"typ": "aufgabe", "ref": r, "label": r}, headers=kopf).status_code in (200, 201)
    return n["id"]


def test_notiz_zeigt_stand_je_verknuepfung_und_zaehler(client, kopf, aufgaben_dienst):
    nid = _notiz_mit_aufgaben(client, kopf, ["a1", "a2", "a3"])
    notiz = client.get(f"/api/notizen/{nid}", headers=kopf).json()
    stand = {v["ref"]: v["stand"] for v in notiz["verknuepfungen"]}
    assert stand == {"a1": "offen", "a2": "erledigt", "a3": "fehlt"}
    assert (notiz["aufgaben_offen"], notiz["aufgaben_erledigt"]) == (1, 1)


def test_liste_fragt_einmal_fuer_alle_notizen(client, kopf, aufgaben_dienst):
    _notiz_mit_aufgaben(client, kopf, ["a1"])
    _notiz_mit_aufgaben(client, kopf, ["a2"])
    client.post("/api/notizen", json={"titel": "ohne"}, headers=kopf)
    aufgaben_dienst.clear()
    liste = client.get("/api/notizen", headers=kopf).json()
    assert len(aufgaben_dienst) == 1
    assert sorted(aufgaben_dienst[0][1]) == ["a1", "a2"]
    zaehler = sorted((n["aufgaben_offen"], n["aufgaben_erledigt"]) for n in liste)
    assert zaehler == [(0, 0), (0, 1), (1, 0)]


def test_termin_verknuepfung_hat_keinen_stand(client, kopf, aufgaben_dienst):
    n = client.post("/api/notizen", json={"titel": "T"}, headers=kopf).json()
    client.post(f"/api/notizen/{n['id']}/verknuepfungen", json={"typ": "termin", "ref": "ev-1", "label": "x"}, headers=kopf)
    notiz = client.get(f"/api/notizen/{n['id']}", headers=kopf).json()
    assert notiz["verknuepfungen"][0]["stand"] is None
    assert (notiz["aufgaben_offen"], notiz["aufgaben_erledigt"]) == (0, 0)


def test_ausfall_gibt_unbekannt_statt_fehler(client, kopf, monkeypatch):
    monkeypatch.setattr(settings, "aufgaben_api_url", "http://aufgaben.invalid")
    monkeypatch.setattr(aufgaben_stand, "_abrufen", lambda sub, ids: None)
    nid = _notiz_mit_aufgaben(client, kopf, ["a1"])
    notiz = client.get(f"/api/notizen/{nid}", headers=kopf).json()
    assert notiz["verknuepfungen"][0]["stand"] is None
    assert notiz["aufgaben_offen"] is None
    assert client.get("/api/notizen", headers=kopf).status_code == 200


def test_abgeschaltet_ruft_nicht_ab(client, kopf, monkeypatch):
    monkeypatch.setattr(aufgaben_stand, "_abrufen", lambda sub, ids: pytest.fail("darf nicht rufen"))
    nid = _notiz_mit_aufgaben(client, kopf, ["a1"])
    assert client.get(f"/api/notizen/{nid}", headers=kopf).json()["aufgaben_offen"] is None


def test_notizbuecher_tragen_stand_je_buch(client, kopf, aufgaben_dienst):
    """Der Ring je Buch kommt vom Dienst, nicht aus den gerade geladenen Notizen."""
    haus = client.post("/api/notizbuecher", json={"name": "Haus"}, headers=kopf).json()
    leer = client.post("/api/notizbuecher", json={"name": "Leer"}, headers=kopf).json()
    for refs in (["a1", "a2"], ["a2"]):
        nid = _notiz_mit_aufgaben(client, kopf, refs)
        client.patch(f"/api/notizen/{nid}", json={"notizbuch_id": haus["id"]}, headers=kopf)
    archiv = _notiz_mit_aufgaben(client, kopf, ["a1"])
    client.patch(f"/api/notizen/{archiv}", json={"notizbuch_id": haus["id"], "archiviert": True}, headers=kopf)
    aufgaben_dienst.clear()
    buecher = {b["name"]: b for b in client.get("/api/notizbuecher", headers=kopf).json()}
    assert len(aufgaben_dienst) == 1
    assert (buecher["Haus"]["aufgaben_offen"], buecher["Haus"]["aufgaben_erledigt"]) == (1, 2)
    assert (buecher["Leer"]["aufgaben_offen"], buecher["Leer"]["aufgaben_erledigt"]) == (0, 0)
    assert leer["aufgaben_offen"] is None


def test_notizbuecher_ohne_aufgaben_dienst_unbekannt(client, kopf, monkeypatch):
    monkeypatch.setattr(settings, "aufgaben_api_url", "http://aufgaben.invalid")
    monkeypatch.setattr(aufgaben_stand, "_abrufen", lambda sub, ids: None)
    buch = client.post("/api/notizbuecher", json={"name": "Haus"}, headers=kopf).json()
    nid = _notiz_mit_aufgaben(client, kopf, ["a1"])
    client.patch(f"/api/notizen/{nid}", json={"notizbuch_id": buch["id"]}, headers=kopf)
    b = client.get("/api/notizbuecher", headers=kopf).json()[0]
    assert b["aufgaben_offen"] is None and b["anzahl_notizen"] == 1
