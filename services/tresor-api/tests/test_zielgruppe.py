"""Nur Tokens fuer diesen Dienst oeffnen den Tresor."""
from time import time

from jose import jwt

from app.config import settings


def _token(aud: str) -> str:
    t = int(time())
    return jwt.encode(
        {"iss": "saganta", "sub": "nutzer-eins", "aud": aud, "iat": t, "exp": t + 60},
        settings.jwt_secret,
        algorithm="HS256",
    )


def test_token_fuer_das_tagebuch_gilt_hier_nicht(client, tresor_daten, kopf):
    assert client.put("/api/tresor", json=tresor_daten, headers=kopf).status_code == 201
    r = client.get("/api/tresor", headers={"Authorization": f"Bearer {_token('tagebuch-api')}"})
    assert r.status_code == 401


def test_kein_cors(client):
    """Kein Browser spricht diesen Dienst an, also gibt es auch keine Freigabe dafuer."""
    r = client.options(
        "/api/tresor",
        headers={"Origin": "https://fremd.example.invalid", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers}
