"""Die Wurzel-Pakete kommen zuerst vom tresor-api, der tagebuch-api ist nur Rueckweg."""
from app import routes_tresor
from app.config import settings


def test_tresor_api_zuerst_dann_tagebuch(monkeypatch):
    gefragt = {}

    def fake(sub, quellen, geheimnis, algorithmus, *, einstellungen=None):
        gefragt["quellen"] = list(quellen)
        gefragt["einstellungen"] = einstellungen
        return "ok", {}

    monkeypatch.setattr(routes_tresor.tresor_wurzel, "pakete_holen", fake)
    routes_tresor.tagebuch_pakete("nutzer-eins")
    assert gefragt["quellen"] == [
        (settings.tresor_api_url, "tresor-api"),
        (settings.tagebuch_api_url, "tagebuch-api"),
    ]
    assert settings.tresor_api_url == "http://saganta-tresor-api:8000"
    # Gestempelt wird ueber aussteller.dienst_token (ES256 nach der Freigabe, 732cecc5).
    assert gefragt["einstellungen"] is settings


PAKET = {"kdf": "PBKDF2-SHA256", "kdf_iterationen": 310000, "salz_passphrase": "c2Fsei1zYWx6LXNhbHotMTY=",
         "wrap_passphrase": "w" * 64, "wrap_passphrase_iv": "aXYtaXYtaXYtaXY="}


def test_passphrase_geht_an_die_wurzel(monkeypatch, client, kopf):
    gefragt = {}

    def fake(sub, quellen, paket, geheimnis, algorithmus, *, einstellungen=None):
        gefragt.update(sub=sub, quellen=list(quellen), paket=paket, einstellungen=einstellungen)
        return "ok", {"wrap_passphrase": paket["wrap_passphrase"]}

    monkeypatch.setattr(routes_tresor.tresor_wurzel, "passphrase_setzen", fake)
    r = client.post("/api/tresor/passphrase", json=PAKET, headers=kopf)
    assert r.status_code == 200
    assert r.json() == {"tagebuch_status": "ok", "tagebuch": {"wrap_passphrase": "w" * 64}}
    assert gefragt["paket"] == PAKET
    assert gefragt["quellen"][0] == (settings.tresor_api_url, "tresor-api")
    assert gefragt["einstellungen"] is settings


def test_passphrase_unerreichbar_ist_503(monkeypatch, client, kopf):
    monkeypatch.setattr(routes_tresor.tresor_wurzel, "passphrase_setzen", lambda *a, **k: ("nicht_erreichbar", None))
    assert client.post("/api/tresor/passphrase", json=PAKET, headers=kopf).status_code == 503


def test_passphrase_ohne_tresor_ist_404(monkeypatch, client, kopf):
    monkeypatch.setattr(routes_tresor.tresor_wurzel, "passphrase_setzen", lambda *a, **k: ("fehlt", None))
    assert client.post("/api/tresor/passphrase", json=PAKET, headers=kopf).status_code == 404


def test_passphrase_schwache_ableitung_abgelehnt(monkeypatch, client, kopf):
    def nie(*a):
        raise AssertionError("darf nicht weitergereicht werden")

    monkeypatch.setattr(routes_tresor.tresor_wurzel, "passphrase_setzen", nie)
    schwach = {**PAKET, "kdf_iterationen": 1000}
    assert client.post("/api/tresor/passphrase", json=schwach, headers=kopf).status_code == 422


def test_passphrase_braucht_anmeldung(client):
    assert client.post("/api/tresor/passphrase", json=PAKET).status_code in (401, 403)


WURZEL = {**PAKET, "salz_wiederherstellung": "c2Fsei1zYWx6LXNhbHotMTc=", "wrap_wiederherstellung": "v" * 64,
          "wrap_wiederherstellung_iv": "aXYtaXYtaXYtaXY="}


def test_wurzel_geht_nur_an_den_tresor_api(monkeypatch, client, kopf):
    gefragt = {}

    def fake(sub, url, zielgruppe, pakete, geheimnis, algorithmus, *, einstellungen=None):
        gefragt.update(url=url, zielgruppe=zielgruppe, pakete=pakete, einstellungen=einstellungen)
        return "ok", {"wrap_passphrase": pakete["wrap_passphrase"]}

    monkeypatch.setattr(routes_tresor.tresor_wurzel, "wurzel_anlegen", fake)
    r = client.put("/api/tresor/wurzel", json=WURZEL, headers=kopf)
    assert r.status_code == 201
    assert r.json() == {"tagebuch_status": "ok", "tagebuch": {"wrap_passphrase": "w" * 64}}
    assert (gefragt["url"], gefragt["zielgruppe"]) == (settings.tresor_api_url, "tresor-api")
    assert gefragt["pakete"] == WURZEL
    assert gefragt["einstellungen"] is settings


def test_wurzel_zweites_anlegen_ist_409(monkeypatch, client, kopf):
    monkeypatch.setattr(routes_tresor.tresor_wurzel, "wurzel_anlegen", lambda *a, **k: ("schon_da", None))
    assert client.put("/api/tresor/wurzel", json=WURZEL, headers=kopf).status_code == 409


def test_wurzel_unerreichbar_ist_503(monkeypatch, client, kopf):
    monkeypatch.setattr(routes_tresor.tresor_wurzel, "wurzel_anlegen", lambda *a, **k: ("nicht_erreichbar", None))
    assert client.put("/api/tresor/wurzel", json=WURZEL, headers=kopf).status_code == 503


def test_wurzel_ohne_notfallzweig_abgelehnt(monkeypatch, client, kopf):
    def nie(*a):
        raise AssertionError("darf nicht weitergereicht werden")

    monkeypatch.setattr(routes_tresor.tresor_wurzel, "wurzel_anlegen", nie)
    assert client.put("/api/tresor/wurzel", json=PAKET, headers=kopf).status_code == 422
    schwach = {**WURZEL, "kdf_iterationen": 1000}
    assert client.put("/api/tresor/wurzel", json=schwach, headers=kopf).status_code == 422


def test_wurzel_braucht_anmeldung(client):
    assert client.put("/api/tresor/wurzel", json=WURZEL).status_code in (401, 403)
