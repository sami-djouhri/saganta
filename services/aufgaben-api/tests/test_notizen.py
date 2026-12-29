"""Endgueltiges Loeschen einer Aufgabe raeumt ihre Verknuepfungen in den Notizen ab.

Seit dem Papierkorb (2026-11-21) erst beim endgueltigen Loeschen: vorher
abgeraeumt kaemen die Verknuepfungen mit der Aufgabe nicht zurueck.
"""

import json

import httpx
from jose import jwt

from app import notizen
from app.config import settings


def _neu(client, kopf):
    return client.post("/api/aufgaben", json={"titel": "Weg damit"}, headers=kopf).json()


def test_endgueltig_loeschen_ruft_die_notizen_im_namen_des_aufrufers(client, kopf, monkeypatch):
    gesehen = []

    def handler(anfrage: httpx.Request) -> httpx.Response:
        gesehen.append(anfrage)
        return httpx.Response(200, json={"entfernt": 1})

    echter_client = httpx.Client
    monkeypatch.setattr(settings, "notizen_api_url", "http://notizen.test")
    monkeypatch.setattr(
        notizen.httpx, "Client", lambda **kw: echter_client(transport=httpx.MockTransport(handler), **kw)
    )
    a = _neu(client, kopf)
    assert client.delete(f"/api/aufgaben/{a['id']}", headers=kopf).status_code == 204
    assert gesehen == [], "im Papierkorb bleiben die Verknuepfungen stehen"
    eintrag = client.get("/api/papierkorb", headers=kopf).json()[0]
    assert client.delete(f"/api/papierkorb/{eintrag['id']}", headers=kopf).status_code == 204

    assert len(gesehen) == 1
    anfrage = gesehen[0]
    assert anfrage.method == "DELETE"
    assert anfrage.url.path == "/api/notizen/verknuepft"
    assert dict(anfrage.url.params) == {"typ": "aufgabe", "ref": a["id"]}
    token = anfrage.headers["Authorization"].removeprefix("Bearer ")
    inhalt = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], audience="notizen-api")
    assert inhalt["sub"] == "nutzer-eins"
    assert inhalt["exp"] - inhalt["iat"] == 60


def test_notizen_aus_hindert_das_loeschen_nicht(client, kopf, monkeypatch):
    def handler(anfrage: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("weg")

    echter_client = httpx.Client
    monkeypatch.setattr(settings, "notizen_api_url", "http://notizen.test")
    monkeypatch.setattr(
        notizen.httpx, "Client", lambda **kw: echter_client(transport=httpx.MockTransport(handler), **kw)
    )
    a = _neu(client, kopf)
    assert client.delete(f"/api/aufgaben/{a['id']}", headers=kopf).status_code == 204
    assert client.get(f"/api/aufgaben/{a['id']}", headers=kopf).status_code == 404


def test_fremde_aufgabe_loest_keinen_aufruf_aus(client, kopf, kopf_zwei, monkeypatch):
    gesehen = []
    monkeypatch.setattr(settings, "notizen_api_url", "http://notizen.test")
    monkeypatch.setattr(notizen, "_abraeumen", lambda me, ref: gesehen.append(ref))
    a = _neu(client, kopf)
    assert client.delete(f"/api/aufgaben/{a['id']}", headers=kopf_zwei).status_code == 404
    assert gesehen == []


def test_abhaken_meldet_einmal_an_die_notizen(client, kopf, monkeypatch):
    gemeldet = []
    monkeypatch.setattr(settings, "notizen_api_url", "http://notizen.test")
    monkeypatch.setattr(notizen, "_erledigt_melden", lambda me, ref: gemeldet.append((me.sub, ref)))
    a = _neu(client, kopf)
    assert client.post(f"/api/aufgaben/{a['id']}/erledigt", headers=kopf).status_code == 200
    # Zweites Abhaken (Warteschlange nach Netzabriss) meldet nicht erneut.
    assert client.post(f"/api/aufgaben/{a['id']}/erledigt", headers=kopf).status_code == 200
    assert [ref for _, ref in gemeldet] == [a["id"]]


def test_erledigt_meldung_trifft_den_richtigen_weg(client, kopf, monkeypatch):
    gesehen = []

    def handler(anfrage: httpx.Request) -> httpx.Response:
        gesehen.append((anfrage.method, anfrage.url.path, anfrage.url.params.get("ref")))
        return httpx.Response(200, json={"abgelegt": [7]})

    echter_client = httpx.Client
    monkeypatch.setattr(settings, "notizen_api_url", "http://notizen.test")
    monkeypatch.setattr(
        notizen.httpx, "Client", lambda **kw: echter_client(transport=httpx.MockTransport(handler), **kw)
    )
    a = _neu(client, kopf)
    client.post(f"/api/aufgaben/{a['id']}/erledigt", headers=kopf)
    assert ("POST", "/api/notizen/aufgabe-erledigt", a["id"]) in gesehen


def test_notizen_aus_bricht_abhaken_nicht(client, kopf, monkeypatch):
    def handler(anfrage):
        raise httpx.ConnectError("weg")

    echter_client = httpx.Client
    monkeypatch.setattr(settings, "notizen_api_url", "http://notizen.test")
    monkeypatch.setattr(
        notizen.httpx, "Client", lambda **kw: echter_client(transport=httpx.MockTransport(handler), **kw)
    )
    a = _neu(client, kopf)
    assert client.post(f"/api/aufgaben/{a['id']}/erledigt", headers=kopf).json()["erledigt"] is True


def test_token_an_notizen_ohne_aussteller_bleibt_hs256(monkeypatch):
    monkeypatch.setattr(settings, "aussteller_kid", "")
    monkeypatch.setattr(settings, "aussteller_schluessel_datei", "")
    token = notizen._token(notizen.Me(sub="u1", email="u1@example.invalid"))
    assert jwt.get_unverified_header(token)["alg"] == "HS256"
    nutzlast = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], audience="notizen-api")
    assert nutzlast["sub"] == "u1" and nutzlast["exp"] - nutzlast["iat"] == 60


def test_token_an_notizen_mit_aussteller_ist_es256_mit_kid(monkeypatch, tmp_path):
    # Pilotkante 732cecc5: mit Schluessel stempelt der Dienst ES256, und die
    # Gegenseite prueft mit dem oeffentlichen Schluessel aus der Ausstellerdatei.
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from saganta_dienst import aussteller

    privat = ec.generate_private_key(ec.SECP256R1())
    datei = tmp_path / "schluessel.pem"
    datei.write_bytes(privat.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    oeffentlich = privat.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    bund_datei = tmp_path / "aussteller.json"
    bund_datei.write_text(json.dumps({"aussteller": {"aufgaben-api": {
        "oeffentlich": oeffentlich, "zielgruppen": ["notizen-api"], "gesperrt": False}}}))
    monkeypatch.setattr(settings, "aussteller_kid", "aufgaben-api", raising=False)
    monkeypatch.setattr(settings, "aussteller_schluessel_datei", str(datei), raising=False)

    token = notizen._token(notizen.Me(sub="u1", email="u1@example.invalid"))
    kopf = jwt.get_unverified_header(token)
    assert kopf["alg"] == "ES256" and kopf["kid"] == "aufgaben-api"
    nutzlast = aussteller.pruefe(token, aussteller.Ausstellerbund(str(bund_datei)), "notizen-api")
    assert nutzlast["sub"] == "u1" and nutzlast["_aussteller"] == "aufgaben-api"
    with __import__("pytest").raises(aussteller.Unbekannt):
        aussteller.pruefe(token, aussteller.Ausstellerbund(str(bund_datei)), "tresor-api")
