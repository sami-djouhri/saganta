"""Mehrere Nummern, Mails, Adressen, Verweise, Beziehungen und Profilbild (seit 2026-12-13)."""
import base64
import os

import pytest

from app import kalender
from tests.test_sicht import MARKE, Geraet, _db_text, _einrichten

#: Kleinstes gueltiges PNG (1x1), als Probebild.
PNG = base64.b64encode(bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)).decode()


@pytest.fixture(autouse=True)
def kal(monkeypatch):
    monkeypatch.setattr(kalender, "aufruf", lambda *a, **kw: None)


@pytest.fixture
def geraet():
    return Geraet()


def _neu(client, kopf, **felder):
    r = client.post("/api/kontakte", json={"name": "Anna", **felder}, headers=kopf)
    assert r.status_code == 201, r.text
    return r.json()


def test_listen_stellen_das_einzelfeld(client, kopf):
    k = _neu(client, kopf, telefone=[{"art": "arbeit", "wert": " 030 1 "}, {"art": "mobil", "wert": "0151"}],
             emails=[{"wert": "a@example.invalid"}],
             adressen=[{"art": "arbeit", "wert": "Büro 1"}, {"art": "wohnung", "wert": "Heim 2"}])
    assert k["telefon"] == "030 1" and k["telefone"][1] == {"art": "mobil", "wert": "0151"}
    assert k["email"] == "a@example.invalid" and k["emails"][0]["art"] == "sonst"
    # Die Wohnung ist die Adresse der Karte, auch wenn sie nicht vorn steht.
    assert k["adresse"] == "Heim 2"


def test_alter_client_ersetzt_nur_den_ersten_eintrag(client, kopf):
    k = _neu(client, kopf, telefone=[{"art": "mobil", "wert": "0151"}, {"art": "privat", "wert": "030"}])
    r = client.patch(f"/api/kontakte/{k['id']}", json={"name": "Anna", "telefon": "0160"}, headers=kopf)
    assert [t["wert"] for t in r.json()["telefone"]] == ["0160", "030"]
    assert r.json()["telefone"][0]["art"] == "mobil"
    r = client.patch(f"/api/kontakte/{k['id']}", json={"telefon": None}, headers=kopf)
    assert r.json()["telefon"] == "030" and len(r.json()["telefone"]) == 1


def test_altbestand_zeigt_einzelfeld_als_liste(client, kopf):
    k = _neu(client, kopf, telefon="0170", adresse="Weg 3")
    assert k["telefone"] == [{"art": "sonst", "wert": "0170"}]
    assert k["adressen"] == [{"art": "wohnung", "wert": "Weg 3"}]
    # Eine neue Liste ersetzt den Altbestand ganz.
    r = client.patch(f"/api/kontakte/{k['id']}", json={"telefone": []}, headers=kopf)
    assert r.json()["telefon"] is None and r.json()["telefone"] == []


def test_suche_findet_weitere_nummern(client, kopf):
    _neu(client, kopf, telefone=[{"wert": "0151"}, {"wert": "0899 42"}])
    treffer = client.get("/api/kontakte", params={"suche": "0899"}, headers=kopf).json()["kontakte"]
    assert [t["name"] for t in treffer] == ["Anna"]


def test_verweise_nur_http(client, kopf):
    r = client.post("/api/kontakte", json={"name": "X", "links": [{"url": "javascript:alert(1)"}]}, headers=kopf)
    assert r.status_code == 422
    k = _neu(client, kopf, links=[{"bezeichnung": "Blog", "url": "https://example.invalid/a"}])
    assert k["links"] == [{"bezeichnung": "Blog", "url": "https://example.invalid/a"}]


def test_beziehung_braucht_kontakt_oder_namen(client, kopf):
    b = _neu(client, kopf)
    r = client.post("/api/kontakte", json={"name": "C", "beziehungen": [{"art": "Schwester"}]}, headers=kopf)
    assert r.status_code == 422
    k = _neu(client, kopf, beziehungen=[{"art": "Schwester", "kontakt_id": b["id"], "name": "Anna"},
                                        {"art": "Onkel", "name": "Bert"}])
    assert k["beziehungen"][0]["kontakt_id"] == b["id"] and k["beziehungen"][1]["kontakt_id"] is None


def test_bild_setzen_lesen_loeschen(client, kopf, kopf_zwei):
    k = _neu(client, kopf)
    assert k["bild_stand"] is None and "bild" not in k
    r = client.put(f"/api/kontakte/{k['id']}/bild", json={"bild": PNG}, headers=kopf)
    assert r.status_code == 200 and r.json()["bild_stand"]
    stand = r.json()["bild_stand"]
    assert client.get(f"/api/kontakte/{k['id']}/bild", headers=kopf).json()["bild"] == PNG
    # Die Liste traegt nur die Kennung, nicht das Bild.
    liste = client.get("/api/kontakte", headers=kopf).json()["kontakte"]
    assert liste[0]["bild_stand"] == stand and "bild" not in liste[0]
    # Mandantenstreng.
    assert client.get(f"/api/kontakte/{k['id']}/bild", headers=kopf_zwei).status_code == 404
    r = client.put(f"/api/kontakte/{k['id']}/bild", json={"bild": PNG}, headers=kopf)
    assert r.json()["bild_stand"] != stand
    assert client.delete(f"/api/kontakte/{k['id']}/bild", headers=kopf).json()["bild_stand"] is None
    assert client.get(f"/api/kontakte/{k['id']}/bild", headers=kopf).status_code == 404


def test_bild_nur_jpeg_oder_png(client, kopf):
    k = _neu(client, kopf)
    fremd = base64.b64encode(b"GIF89a" + os.urandom(20)).decode()
    assert client.put(f"/api/kontakte/{k['id']}/bild", json={"bild": fremd}, headers=kopf).status_code == 422
    assert client.put(f"/api/kontakte/{k['id']}/bild", json={"bild": "kein base64!"}, headers=kopf).status_code == 422
    gross = base64.b64encode(b"\xff\xd8\xff" + bytes(300_000)).decode()
    assert client.put(f"/api/kontakte/{k['id']}/bild", json={"bild": gross}, headers=kopf).status_code in (413, 422)


def test_mit_tresor_liegt_kein_bild_und_keine_liste_offen(client, kopf, geraet):
    k = _neu(client, kopf, name=f"Eva {MARKE}", telefone=[{"wert": "0151"}, {"wert": f"0899{MARKE}"}],
             links=[{"url": f"https://example.invalid/{MARKE}"}])
    client.put(f"/api/kontakte/{k['id']}/bild", json={"bild": PNG}, headers=kopf)
    _einrichten(client, kopf, geraet)
    k = client.get(f"/api/kontakte/{k['id']}", headers=kopf).json()
    klar = geraet.oeffnen(k["chiffre"])
    assert [t["wert"] for t in klar["telefone"]] == ["0151", f"0899{MARKE}"]
    assert klar["links"][0]["url"].endswith(MARKE) and k["telefone"] == [] and k["links"] == []
    bild = client.get(f"/api/kontakte/{k['id']}/bild", headers=kopf).json()
    assert bild["bild"] is None and geraet.oeffnen(bild["chiffre"])["bild"] == PNG
    assert MARKE.encode() not in _db_text()
    # Ein offenes Bild an einem Konto mit Tresor wird sofort versiegelt.
    client.put(f"/api/kontakte/{k['id']}/bild", json={"bild": PNG}, headers=kopf)
    bild = client.get(f"/api/kontakte/{k['id']}/bild", headers=kopf).json()
    assert bild["bild"] is None and geraet.oeffnen(bild["chiffre"])["bild"] == PNG


def test_bild_chiffrat_ohne_tresor_409(client, kopf, geraet):
    k = _neu(client, kopf)
    r = client.put(f"/api/kontakte/{k['id']}/bild", json={"chiffre": geraet.verschluesseln(bild=PNG)}, headers=kopf)
    assert r.status_code == 409


def test_alter_client_ueberschreibt_kein_neueres_chiffrat(client, kopf, geraet):
    _einrichten(client, kopf, geraet)
    k = client.post("/api/kontakte", json={"chiffre": geraet.verschluesseln(name="Fritz"), "felder_stand": 2},
                    headers=kopf).json()
    assert k["felder_stand"] == 2
    r = client.patch(f"/api/kontakte/{k['id']}", json={"chiffre": geraet.verschluesseln(name="Fritz")},
                     headers=kopf)
    assert r.status_code == 409
    r = client.patch(f"/api/kontakte/{k['id']}", json={"chiffre": geraet.verschluesseln(name="Fritz B."),
                                                      "felder_stand": 2}, headers=kopf)
    assert r.status_code == 200
    # Ein Kontakt von einem alten Client darf ein neuer weiter schreiben.
    alt = client.post("/api/kontakte", json={"chiffre": geraet.verschluesseln(name="Gerd")}, headers=kopf).json()
    assert alt["felder_stand"] == 1
    r = client.patch(f"/api/kontakte/{alt['id']}", json={"chiffre": geraet.verschluesseln(name="Gerd"),
                                                        "felder_stand": 2}, headers=kopf)
    assert r.json()["felder_stand"] == 2
