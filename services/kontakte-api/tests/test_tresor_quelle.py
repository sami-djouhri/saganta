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
