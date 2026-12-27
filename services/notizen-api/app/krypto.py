"""Das Chiffrat privater Notizen: Form pruefen und Klartext versiegeln.

Der Dienst kann private Notizen nicht lesen. Er kennt nur zwei Dinge: wie ein
Chiffrat aussehen muss (damit kein Unsinn gespeichert wird) und den
oeffentlichen Einwurf-Schluessel des Kontos (damit er Klartext, der bei ihm
ankommt, sofort versiegeln kann, ohne ihn danach wieder oeffnen zu koennen).

Aufbau, gleich in Web (``apps/notizen/src/lib/sicht/krypto.ts``), App
(``feature-notizen/.../Sichtkrypto.kt``) und hier
(``docs/notizen-sichtmodell.md``):

* ``chiffre`` ist JSON: ``{"v": 1, "art": "nk" | "einwurf", "iv": b64, "c": b64}``,
  bei ``einwurf`` zusaetzlich ``"epk": b64``. Base64 mit Auffuellung.
* Klartext einer Notiz: JSON ``{"titel": str, "inhalt": str, "tags": [str]}``.
* ``nk``: AES-256-GCM mit dem Notiz-Schluessel, IV 12 Byte, ohne AAD.
* ``einwurf``: ECDH P-256 mit einem Wegwerf-Schluessel. ``epk`` ist dessen
  oeffentlicher Punkt unkomprimiert (65 Byte); Schluessel =
  HKDF-SHA256(ikm = gemeinsames Geheimnis (32 Byte), salt = epk,
  info = ``saganta-notizen-einwurf-v1``, 32 Byte); dann AES-256-GCM wie oben.
"""

from __future__ import annotations

import base64
import binascii
import json
import os

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi import HTTPException, status

EINWURF_INFO = b"saganta-notizen-einwurf-v1"
#: Deckel fuer ein Chiffrat (Base64 samt JSON). 4 MiB entsprechen rund 3 MiB
#: Klartext, weit mehr, als eine Notiz je braucht.
CHIFFRE_MAX = 4 * 1024 * 1024


def _b64(daten: bytes) -> str:
    return base64.b64encode(daten).decode()


def _aus_b64(text: object, feld: str, laenge: int | None = None) -> bytes:
    if not isinstance(text, str) or not text:
        raise ValueError(f"{feld} fehlt")
    try:
        roh = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"{feld} ist kein Base64") from exc
    if laenge is not None and len(roh) != laenge:
        raise ValueError(f"{feld} hat {len(roh)} statt {laenge} Byte")
    return roh


def chiffre_pruefen(roh: str) -> str:
    """Form eines Chiffrats pruefen; gibt es unveraendert zurueck oder 422.

    Geprueft wird, was sich ohne Schluessel pruefen laesst: JSON, Version, Art,
    IV-Laenge, Base64, Mindestlaenge (ein GCM-Siegel hat 16 Byte).
    """
    if len(roh) > CHIFFRE_MAX:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Chiffrat zu gross")
    try:
        d = json.loads(roh)
        if not isinstance(d, dict) or d.get("v") != 1:
            raise ValueError("unbekannte Version")
        if d.get("art") not in ("nk", "einwurf"):
            raise ValueError("unbekannte Art")
        _aus_b64(d.get("iv"), "iv", 12)
        if len(_aus_b64(d.get("c"), "c")) < 16:
            raise ValueError("c zu kurz")
        if d["art"] == "einwurf":
            _aus_b64(d.get("epk"), "epk", 65)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Chiffrat ungueltig: {exc}") from exc
    return roh


def oeffentlich_pruefen(spki_b64: str) -> None:
    """Der Einwurf-Schluessel muss ein P-256-Punkt im SPKI-Format sein."""
    try:
        schluessel = serialization.load_der_public_key(_aus_b64(spki_b64, "einwurf_pub"))
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"einwurf_pub ungueltig: {exc}") from exc
    if not isinstance(schluessel, ec.EllipticCurvePublicKey) or schluessel.curve.name != "secp256r1":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "einwurf_pub ist kein P-256-Schluessel")


def einwerfen(spki_b64: str, klartext: dict) -> str:
    """Klartext mit dem oeffentlichen Schluessel versiegeln.

    Danach kann ihn nur noch oeffnen, wer den privaten Teil hat, und der liegt
    unter dem Notiz-Schluessel. Der Wegwerf-Schluessel lebt nur in dieser
    Funktion.
    """
    empfaenger = serialization.load_der_public_key(base64.b64decode(spki_b64))
    assert isinstance(empfaenger, ec.EllipticCurvePublicKey)
    wegwerf = ec.generate_private_key(ec.SECP256R1())
    epk = wegwerf.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    geheimnis = wegwerf.exchange(ec.ECDH(), empfaenger)
    schluessel = HKDF(algorithm=hashes.SHA256(), length=32, salt=epk, info=EINWURF_INFO).derive(geheimnis)
    iv = os.urandom(12)
    c = AESGCM(schluessel).encrypt(iv, json.dumps(klartext, ensure_ascii=False).encode(), None)
    return json.dumps({"v": 1, "art": "einwurf", "epk": _b64(epk), "iv": _b64(iv), "c": _b64(c)})
