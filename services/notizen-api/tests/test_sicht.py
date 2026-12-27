"""Sichtmodell: privat als Vorgabe, Klartext nur in gemeinsamen Buechern (seit 2026-11-22).

Der Test spielt das Geraet: er erzeugt die Schluessel wie Web und App
(Notiz-Schluessel, P-256-Einwurf) und oeffnet, was der Dienst versiegelt hat.
"""
import base64
import json
import os
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MARKE = "Kuckucksuhr-Geheimnis-4711"


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


class Geraet:
    """Was Web und App beim Einrichten erzeugen, ohne Tagebuch-Teil."""

    def __init__(self):
        self.nk = os.urandom(32)
        self.priv = ec.generate_private_key(ec.SECP256R1())

    def pakete(self) -> dict:
        dek = os.urandom(32)  # steht hier fuer den Tagebuch-Schluessel
        iv1, iv2 = os.urandom(12), os.urandom(12)
        pkcs8 = self.priv.private_bytes(
            serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
        spki = self.priv.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        return {
            "nk_wrap": _b64(AESGCM(dek).encrypt(iv1, self.nk, None)), "nk_iv": _b64(iv1),
            "einwurf_pub": _b64(spki),
            "einwurf_priv": _b64(AESGCM(self.nk).encrypt(iv2, pkcs8, None)), "einwurf_priv_iv": _b64(iv2),
        }

    def verschluesseln(self, titel="", inhalt="", tags=()) -> str:
        iv = os.urandom(12)
        klar = json.dumps({"titel": titel, "inhalt": inhalt, "tags": list(tags)}).encode()
        return json.dumps({"v": 1, "art": "nk", "iv": _b64(iv), "c": _b64(AESGCM(self.nk).encrypt(iv, klar, None))})

    def oeffnen(self, chiffre: str) -> dict:
        d = json.loads(chiffre)
        iv, c = base64.b64decode(d["iv"]), base64.b64decode(d["c"])
        if d["art"] == "nk":
            return json.loads(AESGCM(self.nk).decrypt(iv, c, None))
        epk = base64.b64decode(d["epk"])
        gegen = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), epk)
        geheimnis = self.priv.exchange(ec.ECDH(), gegen)
        k = HKDF(hashes.SHA256(), 32, salt=epk, info=b"saganta-notizen-einwurf-v1").derive(geheimnis)
        return json.loads(AESGCM(k).decrypt(iv, c, None))


@pytest.fixture
def geraet():
    return Geraet()


def _einrichten(client, kopf, geraet) -> dict:
    r = client.put("/api/tresor", json=geraet.pakete(), headers=kopf)
    assert r.status_code == 201, r.text
    return r.json()


def _homelab(client, kopf) -> int:
    return next(b["id"] for b in client.get("/api/notizbuecher", headers=kopf).json() if b["name"] == "Homelab")


def test_ohne_tresor_bleibt_alles_wie_bisher(client, kopf):
    r = client.get("/api/tresor", headers=kopf).json()
    assert r["notizen"] is None and r["tagebuch_status"] == "nicht_erreichbar"
    n = client.post("/api/notizen", json={"titel": "Offen", "inhalt": "x"}, headers=kopf).json()
    assert n["privat"] is False and n["titel"] == "Offen"


def test_einrichten_versiegelt_bestand_staende_und_papierkorb(client, kopf, geraet):
    from app.db import SessionLocal
    from app.models import NotizStand

    n = client.post("/api/notizen", json={"titel": "Alt", "inhalt": MARKE, "tags": ["haus"]}, headers=kopf).json()
    weg = client.post("/api/notizen", json={"titel": "Weg", "inhalt": MARKE}, headers=kopf).json()
    client.delete(f"/api/notizen/{weg['id']}", headers=kopf)
    with SessionLocal() as db:
        db.add(NotizStand(owner_sub="nutzer-eins", notiz_id=n["id"], titel="Vorher", inhalt=MARKE,
                          tags="", stand_vom=__import__("app.util", fromlist=["jetzt"]).jetzt()))
        db.commit()

    aus = _einrichten(client, kopf, geraet)
    assert aus["versiegelt"] == 1

    jetzt = client.get(f"/api/notizen/{n['id']}", headers=kopf).json()
    assert jetzt["privat"] is True and jetzt["titel"] == "" and jetzt["inhalt"] == "" and jetzt["tags"] == []
    assert geraet.oeffnen(jetzt["chiffre"]) == {"titel": "Alt", "inhalt": MARKE, "tags": ["haus"]}
    stand = client.get(f"/api/notizen/{n['id']}/staende", headers=kopf).json()[0]
    assert stand["titel"] == "" and geraet.oeffnen(stand["chiffre"])["inhalt"] == MARKE
    korb = client.get("/api/notizen/papierkorb/liste", headers=kopf).json()[0]
    assert korb["titel"] == "" and korb["privat"] and geraet.oeffnen(korb["chiffre"])["titel"] == "Weg"
    # Suche, Tags und die Datei selbst kennen den Klartext nicht mehr.
    assert client.get(f"/api/notizen?q={MARKE}", headers=kopf).json() == []
    assert client.get("/api/notizen/tags", headers=kopf).json() == []
    from app.config import settings

    datei = Path(settings.database_url.removeprefix("sqlite:///"))
    for pfad in [datei, Path(f"{datei}-wal")]:
        if pfad.exists():
            assert MARKE.encode() not in pfad.read_bytes(), pfad
    # Homelab ist gemeinsam, ein zweites Einrichten scheitert.
    buecher = client.get("/api/notizbuecher", headers=kopf).json()
    assert [b["gemeinsam"] for b in buecher if b["name"] == "Homelab"] == [True]
    assert client.put("/api/tresor", json=geraet.pakete(), headers=kopf).status_code == 409


def test_klartext_ohne_gemeinsames_buch_wird_versiegelt(client, kopf, geraet):
    _einrichten(client, kopf, geraet)
    # Wie der Knopf „Notiz dazu“ aus einer anderen App: Klartext mit Verknuepfung.
    r = client.post("/api/notizen", json={
        "titel": "Zum Termin", "inhalt": MARKE,
        "verknuepfung": {"typ": "termin", "ref": "t-1", "label": "Zahnarzt"},
    }, headers=kopf)
    assert r.status_code == 201
    n = r.json()
    assert n["privat"] and n["titel"] == "" and geraet.oeffnen(n["chiffre"])["inhalt"] == MARKE
    gegenseite = client.get("/api/notizen/verknuepft?typ=termin&refs=t-1", headers=kopf).json()
    assert gegenseite["t-1"][0]["privat"] is True and gegenseite["t-1"][0]["titel"] == ""


def test_gemeinsames_buch_bleibt_klartext_und_herkunft_steht(client, kopf, geraet):
    _einrichten(client, kopf, geraet)
    buch = _homelab(client, kopf)
    n = client.post("/api/notizen", json={
        "titel": "Backup", "inhalt": "restic", "notizbuch_id": buch, "herkunft": "Assistent",
    }, headers=kopf).json()
    assert n["privat"] is False and n["titel"] == "Backup" and n["herkunft"] == "Assistent"
    # Herausgenommen: versiegelt.
    r = client.patch(f"/api/notizen/{n['id']}", json={"notizbuch_loesen": True}, headers=kopf).json()
    assert r["privat"] and r["titel"] == "" and geraet.oeffnen(r["chiffre"])["titel"] == "Backup"


def test_geraet_schreibt_chiffrat_und_klartext_daneben_wird_abgelehnt(client, kopf, geraet):
    _einrichten(client, kopf, geraet)
    r = client.post("/api/notizen", json={"chiffre": geraet.verschluesseln("T", MARKE)}, headers=kopf)
    assert r.status_code == 201 and r.json()["privat"]
    r2 = client.post("/api/notizen", json={"titel": "Leck", "chiffre": geraet.verschluesseln("T")}, headers=kopf)
    assert r2.status_code == 422
    r3 = client.post("/api/notizen", json={"chiffre": '{"v":1,"art":"nk","iv":"kurz","c":"x"}'}, headers=kopf)
    assert r3.status_code == 422


def test_klartext_auf_private_notiz_ist_409_und_offen_nur_im_gemeinsamen_buch(client, kopf, geraet):
    _einrichten(client, kopf, geraet)
    n = client.post("/api/notizen", json={"chiffre": geraet.verschluesseln("T", "x")}, headers=kopf).json()
    # Ein alter Client schreibt leere Felder zurueck: abgelehnt, nichts verloren.
    assert client.patch(f"/api/notizen/{n['id']}", json={"titel": "", "inhalt": ""}, headers=kopf).status_code == 409
    assert geraet.oeffnen(client.get(f"/api/notizen/{n['id']}", headers=kopf).json()["chiffre"])["titel"] == "T"
    # Anheften geht weiter, das beruehrt keinen Inhalt.
    assert client.patch(f"/api/notizen/{n['id']}", json={"angeheftet": True}, headers=kopf).status_code == 200
    # Wieder offen: ausserhalb eines gemeinsamen Buchs nicht.
    weg = client.patch(f"/api/notizen/{n['id']}", json={"privat": False, "titel": "T", "inhalt": "x"}, headers=kopf)
    assert weg.status_code == 409
    offen = client.patch(f"/api/notizen/{n['id']}", json={
        "privat": False, "titel": "T", "inhalt": "x", "notizbuch_id": _homelab(client, kopf),
    }, headers=kopf).json()
    assert offen["privat"] is False and offen["titel"] == "T" and offen["chiffre"] is None
    # Neuer Inhalt per Chiffrat macht sie wieder privat.
    zu = client.patch(f"/api/notizen/{n['id']}", json={"chiffre": geraet.verschluesseln("Z")}, headers=kopf).json()
    assert zu["privat"] and zu["titel"] == ""


def test_buch_nicht_mehr_gemeinsam_versiegelt_inhalt(client, kopf, geraet):
    _einrichten(client, kopf, geraet)
    buch = _homelab(client, kopf)
    n = client.post("/api/notizen", json={"titel": "Offen", "notizbuch_id": buch}, headers=kopf).json()
    r = client.put(f"/api/notizbuecher/{buch}", json={"name": "Homelab", "gemeinsam": False}, headers=kopf)
    assert r.status_code == 200 and r.json()["gemeinsam"] is False
    assert client.get(f"/api/notizen/{n['id']}", headers=kopf).json()["privat"] is True


def test_freigabe_privater_notiz_nur_mit_passwort(client, kopf, geraet):
    _einrichten(client, kopf, geraet)
    n = client.post("/api/notizen", json={"chiffre": geraet.verschluesseln("T")}, headers=kopf).json()
    url = f"/api/freigaben/notizen/{n['id']}"
    assert client.post(url, json={"modus": "offen"}, headers=kopf).status_code == 409
    chiffriert = {"modus": "chiffriert", "chiffrat": "QUJD", "iv": "QUJDREVGR0hJSktM", "kdf_salz": "c2Fseg==",
                  "kdf_iterationen": 310000}
    assert client.post(url, json={**chiffriert, "schluessel_quelle": "fragment"}, headers=kopf).status_code == 409
    r = client.post(url, json={**chiffriert, "schluessel_quelle": "passwort"}, headers=kopf)
    assert r.status_code == 201 and r.json()["notiz_titel"] == ""


def test_privat_werden_widerruft_offene_freigabe(client, kopf, geraet):
    n = client.post("/api/notizen", json={"titel": "Geteilt", "inhalt": MARKE}, headers=kopf).json()
    f = client.post(f"/api/freigaben/notizen/{n['id']}", json={"modus": "offen"}, headers=kopf).json()
    _einrichten(client, kopf, geraet)
    alle = client.get("/api/freigaben", headers=kopf).json()
    assert [x["zustand"] for x in alle if x["id"] == f["id"]] == ["widerrufen"]
    assert [x["notiz_titel"] for x in alle] == [""]


def test_anhang_privater_notiz_nur_verschluesselt(client, kopf, geraet):
    _einrichten(client, kopf, geraet)
    n = client.post("/api/notizen", json={"chiffre": geraet.verschluesseln("T")}, headers=kopf).json()
    url = f"/api/notizen/{n['id']}/anhaenge"
    roh = os.urandom(64)
    assert client.post(url, files={"datei": ("a.png", roh, "image/png")}, headers=kopf).status_code == 409
    meta = geraet.verschluesseln("bild.png")
    r = client.post(url, files={"datei": ("x", roh, "application/octet-stream")},
                    data={"meta_chiffre": meta}, headers=kopf)
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["chiffriert"] and a["mime"] == "application/octet-stream" and a["dateiname"] == "verschluesselt.bin"
    assert client.get(f"{url}/{a['id']}", headers=kopf).content == roh


def test_einwurf_und_mandantentrennung(client, kopf, kopf_zwei, geraet):
    _einrichten(client, kopf, geraet)
    assert client.get("/api/tresor/einwurf", headers=kopf).json()["einwurf_pub"]
    assert client.get("/api/tresor/einwurf", headers=kopf_zwei).json()["einwurf_pub"] is None
    # Das zweite Konto schreibt weiter Klartext, es hat keinen Tresor.
    n = client.post("/api/notizen", json={"titel": "Zwei"}, headers=kopf_zwei).json()
    assert n["privat"] is False


def test_tagebuch_pakete_werden_durchgereicht(client, kopf, monkeypatch):
    from app import routes_tresor

    monkeypatch.setattr(routes_tresor, "tagebuch_pakete", lambda sub: ("ok", {"kdf": "PBKDF2-SHA256"}))
    r = client.get("/api/tresor", headers=kopf).json()
    assert r["tagebuch_status"] == "ok" and r["tagebuch"] == {"kdf": "PBKDF2-SHA256"}


def test_pruefvektoren_aus_webcrypto():
    """Die Vektoren aus docs/notizen-sichtmodell (Kopie hier, der Bau sieht docs/ nicht).

    Erzeugt mit WebCrypto: der Dienst muss ihr Format annehmen, und sein
    Einwurf-Verfahren muss dasselbe sein, das ein Geraet oeffnet.
    """
    from app.krypto import chiffre_pruefen, einwerfen, oeffentlich_pruefen

    v = json.loads((Path(__file__).parent / "sicht_vektoren.json").read_text())
    oeffentlich_pruefen(v["notizen"]["einwurf_pub"])
    for art in ("chiffre_nk", "chiffre_einwurf", "meta_chiffre"):
        chiffre_pruefen(v[art])
    g = Geraet()
    g.nk = base64.b64decode(v["nk"])
    g.priv = serialization.load_der_private_key(base64.b64decode(v["einwurf_pkcs8"]), None)
    assert g.oeffnen(v["chiffre_nk"]) == v["klartext"]
    assert g.oeffnen(v["chiffre_einwurf"]) == v["klartext"]
    # Und was der Dienst versiegelt, oeffnet der Schluessel aus WebCrypto.
    assert g.oeffnen(einwerfen(v["notizen"]["einwurf_pub"], {"titel": "x"})) == {"titel": "x"}
    # Der Notiz-Schluessel liegt unter dem Tagebuch-Schluessel.
    dek = base64.b64decode(v["tagebuch"]["dek"])
    nk = AESGCM(dek).decrypt(base64.b64decode(v["notizen"]["nk_iv"]), base64.b64decode(v["notizen"]["nk_wrap"]), None)
    assert nk == g.nk


def test_privaten_stand_zurueckholen_versiegelt_reste(client, kopf, geraet):
    _einrichten(client, kopf, geraet)
    n = client.post("/api/notizen", json={"chiffre": geraet.verschluesseln("T", "alt")}, headers=kopf).json()
    client.patch(f"/api/notizen/{n['id']}", json={
        "privat": False, "titel": "Offen", "inhalt": MARKE, "notizbuch_id": _homelab(client, kopf),
        "neuer_stand": True,
    }, headers=kopf)
    f = client.post(f"/api/freigaben/notizen/{n['id']}", json={"modus": "offen"}, headers=kopf).json()
    staende = client.get(f"/api/notizen/{n['id']}/staende", headers=kopf).json()
    privat = [s for s in staende if s["chiffre"]][0]
    r = client.post(f"/api/notizen/{n['id']}/staende/{privat['id']}/wiederherstellen", headers=kopf).json()
    assert r["privat"] and r["titel"] == ""
    # Der eben abgelegte Klartext-Stand ist versiegelt, die offene Freigabe zu.
    for s in client.get(f"/api/notizen/{n['id']}/staende", headers=kopf).json():
        assert s["chiffre"] and s["titel"] == ""
    alle = client.get("/api/freigaben", headers=kopf).json()
    assert [x["zustand"] for x in alle if x["id"] == f["id"]] == ["widerrufen"]
