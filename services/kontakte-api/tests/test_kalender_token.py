"""Das Token an den kalender-bff: HS256 bis zur Freigabe, danach ES256 mit eigenem kid (732cecc5)."""
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from jose import jwt

from app import kalender
from app.auth import Me
from app.config import settings


def test_ohne_schluessel_hs256(monkeypatch):
    monkeypatch.setattr(settings, "aussteller_kid", "")
    monkeypatch.setattr(settings, "aussteller_schluessel_datei", "")
    token = kalender._token(Me(sub="nutzer-1", email="wer@example.invalid"))
    nutzlast = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], audience="kalender-bff")
    assert nutzlast["sub"] == "nutzer-1"


def test_mit_schluessel_es256(monkeypatch, tmp_path):
    privat = ec.generate_private_key(ec.SECP256R1())
    datei = tmp_path / "schluessel.pem"
    datei.write_text(privat.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()).decode())
    oeffentlich = privat.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    monkeypatch.setattr(settings, "aussteller_kid", "kontakte-api")
    monkeypatch.setattr(settings, "aussteller_schluessel_datei", str(datei))
    token = kalender._token(Me(sub="nutzer-1", email="wer@example.invalid"))
    assert jwt.get_unverified_header(token)["kid"] == "kontakte-api"
    nutzlast = jwt.decode(token, oeffentlich, algorithms=["ES256"], audience="kalender-bff")
    assert (nutzlast["sub"], nutzlast["email"]) == ("nutzer-1", "wer@example.invalid")
