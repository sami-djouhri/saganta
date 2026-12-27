"""Verschluesselte Kontakte (seit 2026-11-22): der Dienst verwahrt nur Chiffrat.

Der Test spielt das Geraet: er erzeugt die Schluessel wie Web und App
(Kontakt-Schluessel, P-256-Einwurf) und oeffnet, was der Dienst versiegelt hat.
"""
import base64
import json
import os

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app import kalender, routes_tresor
from app.config import settings

MARKE = "Kuckucksweg-4711"


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


class Geraet:
    def __init__(self):
        self.kk = os.urandom(32)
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
            "kk_wrap": _b64(AESGCM(dek).encrypt(iv1, self.kk, None)), "kk_iv": _b64(iv1),
            "einwurf_pub": _b64(spki),
            "einwurf_priv": _b64(AESGCM(self.kk).encrypt(iv2, pkcs8, None)), "einwurf_priv_iv": _b64(iv2),
        }

    def verschluesseln(self, **klar) -> str:
        iv = os.urandom(12)
        roh = json.dumps(klar).encode()
        return json.dumps({"v": 1, "art": "kk", "iv": _b64(iv), "c": _b64(AESGCM(self.kk).encrypt(iv, roh, None))})

    def oeffnen(self, chiffre: str) -> dict:
        d = json.loads(chiffre)
        iv, c = base64.b64decode(d["iv"]), base64.b64decode(d["c"])
        if d["art"] == "kk":
            return json.loads(AESGCM(self.kk).decrypt(iv, c, None))
        epk = base64.b64decode(d["epk"])
        gegen = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), epk)
        geheimnis = self.priv.exchange(ec.ECDH(), gegen)
        k = HKDF(hashes.SHA256(), 32, salt=epk, info=b"saganta-kontakte-einwurf-v1").derive(geheimnis)
        return json.loads(AESGCM(k).decrypt(iv, c, None))


@pytest.fixture
def geraet():
    return Geraet()


@pytest.fixture
def kal(monkeypatch):
    gesehen: list = []
    antworten: dict = {}

    def aufruf(me, methode, pfad, **kw):
        gesehen.append((me.sub, methode, pfad, kw.get("json"), kw.get("params")))
        antwort = antworten.get((methode, pfad))
        if isinstance(antwort, Exception):
            raise antwort
        return antwort

    monkeypatch.setattr(kalender, "aufruf", aufruf)
    return gesehen, antworten


def _letzter_abgleich(gesehen):
    return [j["eintraege"] for _, m, p, j, _ in gesehen if (m, p) == ("PUT", "/api/contacts/abgleich")][-1]


def _einrichten(client, kopf, geraet) -> dict:
    r = client.put("/api/tresor", json=geraet.pakete(), headers=kopf)
    assert r.status_code == 201, r.text
    return r.json()


def _db_text() -> bytes:
    pfad = settings.database_url.removeprefix("sqlite:///")
    roh = b""
    for endung in ("", "-wal"):
        if os.path.exists(pfad + endung):
            with open(pfad + endung, "rb") as f:
                roh += f.read()
    return roh


def test_ohne_tresor_bleibt_alles_wie_bisher(kal, client, kopf):
    r = client.get("/api/tresor", headers=kopf).json()
    assert r["kontakte"] is None and r["tagebuch_status"] == "nicht_erreichbar"
    k = client.post("/api/kontakte", json={"name": "Anna"}, headers=kopf).json()
    assert k["name"] == "Anna" and k["privat"] is False and k["chiffre"] is None


def test_chiffrat_ohne_tresor_ist_409(kal, client, kopf, geraet):
    r = client.post("/api/kontakte", json={"chiffre": geraet.verschluesseln(name="X")}, headers=kopf)
    assert r.status_code == 409


def test_einrichten_versiegelt_bestand_samt_papierkorb(kal, client, kopf, geraet):
    a = client.post("/api/kontakte", json={
        "name": f"Anna {MARKE}", "telefon": "0123", "geburtstag": "1990-02-28",
        "jahrestage": [{"bezeichnung": "Hochzeitstag", "datum": "2020-06-20"}],
        "termine": [{"ref": "t-1", "label": "Kaffee"}],
    }, headers=kopf).json()
    b = client.post("/api/kontakte", json={"name": f"Ben {MARKE}"}, headers=kopf).json()
    client.delete(f"/api/kontakte/{b['id']}", headers=kopf)

    assert _einrichten(client, kopf, geraet) == {"versiegelt": 2}

    k = client.get(f"/api/kontakte/{a['id']}", headers=kopf).json()
    assert k["privat"] is True and k["name"] == "" and k["telefon"] is None and k["geburtstag"] is None
    assert geraet.oeffnen(k["chiffre"])["name"] == f"Anna {MARKE}"
    assert geraet.oeffnen(k["chiffre"])["jahrestage"][0]["bezeichnung"] == "Hochzeitstag"
    assert k["termine"] == [{"ref": "t-1", "label": "Kaffee", "start": None}]
    assert k["spiegel"] == [{"art": "geburtstag", "md": "02-28"}, {"art": "jahrestag", "md": "06-20"}]
    korb = client.get("/api/papierkorb", headers=kopf).json()
    assert korb[0]["privat"] is True and geraet.oeffnen(korb[0]["chiffre"])["name"] == f"Ben {MARKE}"
    # Nach VACUUM steht der Name nirgends mehr in der Datei.
    assert MARKE.encode() not in _db_text()


def test_kalender_bekommt_nur_tag_und_monat(kal, client, kopf, geraet):
    a = client.post("/api/kontakte", json={
        "name": "Anna", "geburtstag": "1992-02-29",
        "jahrestage": [{"bezeichnung": "Hochzeitstag", "datum": "2020-06-20"}],
    }, headers=kopf).json()
    _einrichten(client, kopf, geraet)
    zeilen = _letzter_abgleich(kal[0])
    assert zeilen[0] == {"id": a["id"], "name": "Geburtstag (privat)", "birthday": "2000-02-29",
                         "art": "geburtstag_privat"}
    assert zeilen[1]["name"] == "Jahrestag (privat)" and zeilen[1]["art"] == "jahrestag_privat"
    assert "Anna" not in json.dumps(zeilen) and "1992" not in json.dumps(zeilen)


def test_zweites_einrichten_409(kal, client, kopf, geraet):
    _einrichten(client, kopf, geraet)
    assert client.put("/api/tresor", json=geraet.pakete(), headers=kopf).status_code == 409


def test_geraet_schreibt_chiffrat_mit_spiegel(kal, client, kopf, geraet):
    _einrichten(client, kopf, geraet)
    r = client.post("/api/kontakte", json={
        "chiffre": geraet.verschluesseln(name="Clara"), "spiegel": [{"art": "geburtstag", "md": "12-24"}],
        "herkunft": "app:00112233",
    }, headers=kopf)
    assert r.status_code == 201, r.text
    k = r.json()
    assert k["privat"] and geraet.oeffnen(k["chiffre"])["name"] == "Clara"
    assert _letzter_abgleich(kal[0])[0]["birthday"] == "2000-12-24"

    neu = geraet.verschluesseln(name="Clara B.")
    r = client.patch(f"/api/kontakte/{k['id']}", json={"chiffre": neu, "spiegel": []}, headers=kopf)
    assert r.status_code == 200 and geraet.oeffnen(r.json()["chiffre"])["name"] == "Clara B."
    assert _letzter_abgleich(kal[0]) == []


def test_klartext_und_chiffrat_gemischt_422(kal, client, kopf, geraet):
    _einrichten(client, kopf, geraet)
    r = client.post("/api/kontakte", json={"chiffre": geraet.verschluesseln(name="X"), "name": "X"}, headers=kopf)
    assert r.status_code == 422
    k = client.post("/api/kontakte", json={"chiffre": geraet.verschluesseln(name="X")}, headers=kopf).json()
    r = client.patch(f"/api/kontakte/{k['id']}", json={"spiegel": []}, headers=kopf)
    assert r.status_code == 422


def test_klartext_auf_verschluesselten_kontakt_409(kal, client, kopf, geraet):
    a = client.post("/api/kontakte", json={"name": "Anna"}, headers=kopf).json()
    _einrichten(client, kopf, geraet)
    r = client.patch(f"/api/kontakte/{a['id']}", json={"name": "Anna", "telefon": ""}, headers=kopf)
    assert r.status_code == 409
    # Termine bleiben offen und lassen sich weiter setzen.
    r = client.patch(f"/api/kontakte/{a['id']}", json={"termine": [{"ref": "t-9", "label": "Arzt"}]}, headers=kopf)
    assert r.status_code == 200 and r.json()["termine"][0]["ref"] == "t-9"


def test_klartext_von_altem_client_wird_versiegelt(kal, client, kopf, geraet):
    _einrichten(client, kopf, geraet)
    r = client.post("/api/kontakte", json={"name": f"Dora {MARKE}", "telefon": "0170",
                                           "geburtstag": "1985-03-01", "herkunft": "telefon:abcdef01"},
                    headers=kopf)
    assert r.status_code == 201
    k = r.json()
    assert k["privat"] and k["name"] == "" and geraet.oeffnen(k["chiffre"])["telefon"] == "0170"
    assert k["spiegel"] == [{"art": "geburtstag", "md": "03-01"}]


def test_suche_laesst_verschluesselte_immer_durch(kal, client, kopf, geraet):
    client.post("/api/kontakte", json={"name": "Anna"}, headers=kopf)
    _einrichten(client, kopf, geraet)
    liste = client.get("/api/kontakte", params={"suche": "zzz", "gruppe": "Familie"}, headers=kopf).json()
    assert len(liste["kontakte"]) == 1 and liste["kontakte"][0]["privat"]


def test_tresor_ist_mandantenstreng(kal, client, kopf, kopf_zwei, geraet):
    _einrichten(client, kopf, geraet)
    assert client.get("/api/tresor", headers=kopf_zwei).json()["kontakte"] is None
    k = client.post("/api/kontakte", json={"name": "Erik"}, headers=kopf_zwei).json()
    assert k["privat"] is False


def test_einwurf_unsinn_422(kal, client, kopf, geraet):
    p = geraet.pakete()
    p["einwurf_pub"] = _b64(b"x" * 60)
    assert client.put("/api/tresor", json=p, headers=kopf).status_code == 422


def test_tagebuch_pakete_werden_durchgereicht(kal, client, kopf, monkeypatch):
    monkeypatch.setattr(routes_tresor, "tagebuch_pakete", lambda sub: ("ok", {"kdf": "PBKDF2-SHA256"}))
    r = client.get("/api/tresor", headers=kopf).json()
    assert r["tagebuch_status"] == "ok" and r["tagebuch"] == {"kdf": "PBKDF2-SHA256"}


def test_orte_liefert_verschluesselte(kal, client, kopf, geraet):
    _einrichten(client, kopf, geraet)
    k = client.post("/api/kontakte", json={"chiffre": geraet.verschluesseln(name="F", lat=1.0, lon=2.0)},
                    headers=kopf).json()
    orte = client.get("/api/orte", headers=kopf).json()
    assert orte["orte"] == [] and orte["verschluesselt"] == [{"id": k["id"], "chiffre": k["chiffre"]}]


def test_ort_aufloesen_ohne_adresssuche_503(kal, client, kopf):
    r = client.post("/api/orte/aufloesen", json={"adresse": "Hauptstrasse 1, Musterstadt"}, headers=kopf)
    assert r.status_code == 503


def test_ort_aufloesen_speichert_nichts(kal, client, kopf, monkeypatch):
    from app import orte

    monkeypatch.setattr(settings, "adresssuche_url", "http://adressen.invalid")
    monkeypatch.setattr(orte, "aufloesen", lambda a: orte.Fund(50.1, 8.6, "strasse"))
    r = client.post("/api/orte/aufloesen", json={"adresse": f"Hauptstrasse 1, {MARKE}"}, headers=kopf)
    assert r.json() == {"gefunden": True, "lat": 50.1, "lon": 8.6, "genauigkeit": "strasse"}
    assert MARKE.encode() not in _db_text()


def test_termine_suchen_ueber_den_kalender(kal, client, kopf):
    kal[1][("GET", "/api/events/range")] = [
        {"id": "e1", "title": "Zahnarzt", "start": "2026-11-23T10:00:00"},
        {"id": "e2", "title": "Kaffee mit Anna"},
    ]
    r = client.get("/api/termine", params={"suche": "kaffee"}, headers=kopf)
    assert r.json() == [{"ref": "e2", "label": "Kaffee mit Anna", "start": None}]


def test_termine_ohne_kalender_502(kal, client, kopf):
    kal[1][("GET", "/api/events/range")] = kalender.KalenderNichtErreichbar("weg")
    assert client.get("/api/termine", headers=kopf).status_code == 502


def test_verweise_am_termin_nennen_keinen_privaten_namen(kal, client, kopf, kopf_zwei, geraet):
    offen = client.post("/api/kontakte", json={"name": "Gerd", "termine": [{"ref": "t-1"}]},
                        headers=kopf_zwei).json()
    _einrichten(client, kopf, geraet)
    privat = client.post("/api/kontakte", json={"chiffre": geraet.verschluesseln(name="Hanna"),
                                                "termine": [{"ref": "t-1", "label": "Treffen"}]},
                         headers=kopf).json()
    assert client.get("/api/verweise/termin/t-1", headers=kopf).json() == [
        {"id": privat["id"], "privat": True, "name": ""}]
    assert client.get("/api/verweise/termin/t-1", headers=kopf_zwei).json() == [
        {"id": offen["id"], "privat": False, "name": "Gerd"}]


def test_verweise_aller_termine_in_einem_aufruf(kal, client, kopf, kopf_zwei, geraet):
    """Sammelabruf fuer die Wochenansicht: nur verknuepfte Termine, je Konto."""
    assert client.get("/api/verweise/termine", headers=kopf_zwei).json() == {}
    gerd = client.post("/api/kontakte", json={"name": "Gerd", "termine": [{"ref": "t-1"}, {"ref": "t-1"}]},
                       headers=kopf_zwei).json()
    ida = client.post("/api/kontakte", json={"name": "Ida", "termine": [{"ref": "t-1"}, {"ref": "t-2"}]},
                      headers=kopf_zwei).json()
    client.post("/api/kontakte", json={"name": "Ohne"}, headers=kopf_zwei)
    weg = client.post("/api/kontakte", json={"name": "Weg", "termine": [{"ref": "t-3"}]},
                      headers=kopf_zwei).json()
    assert client.delete(f"/api/kontakte/{weg['id']}", headers=kopf_zwei).status_code < 300
    _einrichten(client, kopf, geraet)
    privat = client.post("/api/kontakte", json={"chiffre": geraet.verschluesseln(name="Hanna"),
                                                "termine": [{"ref": "t-1"}, {"ref": "s::2027-01-05"}]},
                         headers=kopf).json()

    erg = client.get("/api/verweise/termine", headers=kopf_zwei).json()
    assert set(erg) == {"t-1", "t-2"}
    assert sorted(v["name"] for v in erg["t-1"]) == ["Gerd", "Ida"]
    assert {v["id"] for v in erg["t-1"]} == {gerd["id"], ida["id"]}
    assert erg["t-2"] == [{"id": ida["id"], "privat": False, "name": "Ida"}]
    assert client.get("/api/verweise/termine", headers=kopf).json() == {
        "t-1": [{"id": privat["id"], "privat": True, "name": ""}],
        "s::2027-01-05": [{"id": privat["id"], "privat": True, "name": ""}],
    }


def test_kontotabellen_kennen_den_tresor():
    from app.konto import PLAN

    assert "kontakt_tresore" in {s.tabelle for s in PLAN.schritte}



def test_pruefvektoren_lassen_sich_oeffnen():
    """Die Vektoren aus docs/kontakte-sichtmodell (zweite, schlichte Umsetzung)."""
    from pathlib import Path

    v = json.loads((Path(__file__).parent / "sicht_vektoren.json").read_text())
    dek = base64.b64decode(v["tagebuch"]["dek"])
    k = v["kontakte"]
    kk = AESGCM(dek).decrypt(base64.b64decode(k["kk_iv"]), base64.b64decode(k["kk_wrap"]), None)
    assert _b64(kk) == v["kk"]
    pkcs8 = AESGCM(kk).decrypt(base64.b64decode(k["einwurf_priv_iv"]), base64.b64decode(k["einwurf_priv"]), None)
    g = Geraet()
    g.kk = kk
    g.priv = serialization.load_der_private_key(pkcs8, password=None)
    assert g.oeffnen(v["chiffre_kk"]) == v["klartext"]
    assert g.oeffnen(v["chiffre_einwurf"]) == v["klartext"]


def test_eigener_einwurf_oeffnet_mit_dem_pruefschluessel():
    """Was dieser Dienst versiegelt, oeffnet ein Geraet mit dem Vektor-Schluessel."""
    from pathlib import Path

    from app.krypto import einwerfen

    v = json.loads((Path(__file__).parent / "sicht_vektoren.json").read_text())
    g = Geraet()
    g.priv = serialization.load_der_private_key(base64.b64decode(v["einwurf_pkcs8"]), password=None)
    assert g.oeffnen(einwerfen(v["kontakte"]["einwurf_pub"], v["klartext"])) == v["klartext"]
